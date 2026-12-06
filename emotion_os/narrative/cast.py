"""人物情绪与感情线（v1.0）：角色档案 → 各自的引擎；关系事件按视角分发。

输入 ``emotion-cast/1``（JSON）：

    {"version": "emotion-cast/1",
     "characters": [{"id": "主角", "goals": {"esteem": 0.6}, "personality": {"neuroticism": 0.2},
                     "liking": {"甲": 0.5}, "romance": {"甲": 0.0}, "foreknowledge": 0.9,
                     "regulation": 0.8, "empathic": 0.5, "sensitized": ["前世父亲病逝"]}],
     "scenes": [{"id": "s1", "chapter": 3, "present": ["主角", "甲", "乙"],
                 "events": [{"type": "bond_gesture", "actor": "主角", "target": "甲",
                             "public": 0.6, "delta": 0.5}],
                 "expect": [{"who": "乙", "emotions": ["jealousy"]}]}]}

关系事件词库（都市/校园/多女主常用的人际动作）：
  humiliate 当众看轻、win 当众赢、bond_gesture 示好/维护、help 帮忙、reject 拒绝/断联、
  reveal_identity 身份或实力曝光、tease 打闹、exclude 排挤、custom 直接给 Event 字段。
每个动作对施动者、受动者、在场旁观者各生成一条事件；旁观者按各自好恶评价
（同一事件，不同主体，不同情绪——评价先行）。

叙事层规则（自设，docs/narrative-layer.md）：
- 好感更新：被示好/帮助 → 对施动者好感 +0.15×幅度；被看轻/拒绝 → −0.2×程度。上限 ±1。
  好感与心动（romance）分开：心动只在 bond_gesture 带 romantic 时 +0.1×幅度。
- 心动强度按受动者对施动者的心动底子调制（心动 0 的人收到示好不出心动，只出温情）。
- 吃醋：在场且对施动者有心动底子（≥0.2）的第三方，看到施动者向别人示好 → 关系域上行比较，
  按心动底子伤到自己的联结目标，另有一条失落事件。应得感随她对被示好者的好感：
  喜欢对方 → 觉得「她配」，失落为主、嫉妒轻；中立或讨厌 → 嫉妒为主。
- 当众赢带 exposed（落败者本是理亏方被当场揭穿）：落败者出羞耻、恐惧，不出义愤。
- 旁观在乎的人被看轻：按好感伤到旁观者的联结目标（心疼 = 共情疼痛 × 好感的前提）。
- 书中人物的事件一律关掉安全/虚构框架（safety_frame=0）；custom 事件按调用方给的值，且必须写 who。
- 旁观当众赢：喜欢/中立于赢家 → 为他高兴、钦佩；讨厌赢家 → 上行比较（羡慕、怨）。
- 旁观两人关系升温：强度取对两人好感的较小值；对任一方没有好感就不出「磕到了」。
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from ..core.agent import AgentProfile
from ..core.event import AestheticInfo, BondInfo, Event, MoralInfo, PlayInfo, SocialInfo
from ..core.types import EventCategory as C
from ..core.types import Goal, Intent, Personality, TimeOrientation
from ..engine import EmotionEngine
from ..generation.catalog import CATALOG

DEFAULT_GOALS = {"esteem": 0.6, "bond": 0.6, "justice": 0.5, "wealth": 0.4}
ROMANCE_FLOOR = 0.2


@dataclass
class Character:
    id: str
    profile: AgentProfile
    romance: dict[str, float] = field(default_factory=dict)
    foreknowledge: float = 0.0


def character_from_spec(d: dict) -> Character:
    goals = d.get("goals") or DEFAULT_GOALS
    pers = d.get("personality") or {}
    prof = AgentProfile(
        agent_id=d["id"],
        goals={g: Goal(g, g, float(v)) for g, v in goals.items()},
        personality=Personality(**{k: float(v) for k, v in pers.items()}),
        regulation_capacity=float(d.get("regulation", 0.5)),
        empathic_trait=float(d.get("empathic", 0.5)),
        sensation_seeking=float(d.get("sensationSeeking", 0.5)),
        liking={k: float(v) for k, v in (d.get("liking") or {}).items()},
        sensitized_keys=set(d.get("sensitized") or ()),
    )
    return Character(d["id"], prof, {k: float(v) for k, v in (d.get("romance") or {}).items()},
                     float(d.get("foreknowledge", 0.0)))


def _clamp(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def perspective_events(ev: dict, who: Character, chars: dict[str, Character]) -> list[Event]:
    """把一个关系动作折成 who 视角的事件（who 不相干时返回空）。"""
    t = ev["type"]
    actor, target = ev.get("actor"), ev.get("target")
    pub = float(ev.get("public", 0.0))
    me = who.id
    att = lambda other: who.profile.attitude_toward(other) if other else 0.0  # noqa: E731
    if t == "custom":
        # custom 必须写明是谁的视角：同一条以自身为对象的事件发给所有在场者会张冠李戴
        if not ev.get("who"):
            raise ValueError("custom 事件必须写 who（这条事件是谁经历的）")
        if ev["who"] != me:
            return []
        fields = dict(ev.get("event") or {})
        try:
            fields["category"] = C(fields.get("category", "H_novelty"))
            for key, cls in (("moral", MoralInfo), ("social", SocialInfo), ("bond", BondInfo),
                             ("aesthetic", AestheticInfo), ("play", PlayInfo)):
                if isinstance(fields.get(key), dict):
                    fields[key] = cls(**fields[key])
            if "intent" in fields:
                fields["intent"] = Intent(fields["intent"])
            if "time_orientation" in fields:
                fields["time_orientation"] = TimeOrientation(fields["time_orientation"])
            return [Event(**fields)]
        except TypeError as exc:      # 未知字段：按输入错误报，不抛内部异常
            raise ValueError(f"custom 事件字段不合法：{exc}") from exc
    if t == "humiliate":
        sev = float(ev.get("severity", 0.6))
        if me == target:
            return [Event(C.VIOLATION, description="被当众看轻", affects="self", caused_by=actor,
                          intent=Intent.DELIBERATE, goal_impacts={"esteem": -0.6 * sev},
                          novelty=0.4, pleasantness=-0.5, control_hint=float(ev.get("control", 0.35)),
                          public_setting=pub, foreknowledge=who.foreknowledge,
                          moral=MoralInfo(severity=sev, victim="self", violator=actor),
                          stimulus_key=f"humiliate:{actor}")]
        if me == actor:
            return [Event(C.COMPARISON, description="看轻对方", affects=target, caused_by="self",
                          novelty=0.4, public_setting=pub,
                          social=SocialInfo(direction="down", deservedness=0.6, domain="status"))]
        care = max(0.0, att(target))       # 在乎的人被看轻：伤到「我」的联结目标（心疼的前提）
        return [Event(C.VIOLATION, description="旁观对方被看轻", affects=target, caused_by=actor,
                      intent=Intent.DELIBERATE, novelty=0.4, public_setting=pub,
                      goal_impacts={"bond": -0.6 * care} if care > 0 else {},
                      pleasantness=-0.4 * care,
                      moral=MoralInfo(severity=sev, victim=target, violator=actor))]
    if t == "win":
        over = ev.get("over")
        kind = ev.get("kind", "status")
        goal = {"money": "wealth", "status": "esteem", "capability": "craft"}.get(kind, "esteem")
        if me == actor:
            return [Event(C.ACHIEVEMENT, description="当众赢", affects="self", caused_by="self",
                          intent=Intent.DELIBERATE, goal_impacts={goal: 0.8, "esteem": 0.5},
                          novelty=0.6, pleasantness=0.7, expectancy_violation=0.5,
                          effort=float(ev.get("effort", 0.6)), public_setting=pub,
                          justice_restored=0.7 if over else 0.0, justice_target=over)]
        if me == over and ev.get("exposed"):
            # 败露：落败者本是理亏方（栽赃、作弊被当场揭穿）——不是受害者，不出义愤；
            # 自己造成的违规当众曝光 → 羞耻/内疚，后果临头 → 恐惧
            sev = float(ev.get("severity", 0.7))
            return [Event(C.VIOLATION, description="自己干的事当众败露", affects="self", caused_by="self",
                          goal_impacts={"esteem": -0.7}, novelty=0.7, pleasantness=-0.6,
                          public_setting=pub, safety_frame=0.0,
                          moral=MoralInfo(severity=sev, victim=actor, violator="self")),
                    Event(C.THREAT, description="要被追究", affects="self", caused_by=actor,
                          goal_impacts={"esteem": -0.8 * sev}, novelty=0.6, pleasantness=-0.6,
                          probability=0.85, control_hint=0.15, urgency=0.8,
                          time_orientation=TimeOrientation.FUTURE, public_setting=pub)]
        if me == over:
            return [Event(C.COMPARISON, description="被对方当众压过", affects=actor,
                          novelty=0.6, public_setting=pub,
                          social=SocialInfo(direction="up", deservedness=0.4, domain="status")),
                    Event(C.VIOLATION, description="当众落败", affects="self", caused_by=actor,
                          goal_impacts={"esteem": -0.6}, novelty=0.5, pleasantness=-0.5,
                          public_setting=pub, control_hint=0.25,
                          moral=MoralInfo(severity=0.4, victim="self", violator=actor))]
        # 旁观者按各自好恶分流：喜欢/中立于赢家 → 为他高兴与钦佩；讨厌赢家 → 上行比较（羡慕/怨）
        if att(actor) >= 0:
            out = [Event(C.ACHIEVEMENT, description="旁观对方当众赢", affects=actor, caused_by=actor,
                         goal_impacts={"esteem": 0.6}, novelty=0.6, pleasantness=0.3,
                         justice_restored=0.7 if over else 0.0, justice_target=over,
                         aesthetic=AestheticInfo(skill=float(ev.get("skill", 0.7))))]
        else:
            out = [Event(C.COMPARISON, description="旁观讨厌的人当众赢", affects=actor, novelty=0.6,
                         public_setting=pub, pleasantness=-0.3,
                         social=SocialInfo(direction="up", deservedness=0.3, domain="status"))]
        if over:
            out.append(Event(C.COMPARISON, description="旁观对方的对手失势", affects=over,
                             novelty=0.5, social=SocialInfo(direction="down", deservedness=0.7)))
        return out
    if t in ("bond_gesture", "help"):
        delta = float(ev.get("delta", 0.5))
        romantic = bool(ev.get("romantic", t == "bond_gesture"))
        if me == target:
            flutter = who.romance.get(actor, 0.0) if romantic else 0.0
            sudden = bool(ev.get("sudden", pub > 0.4 or delta >= 0.6))
            out = [Event(C.BOND, description="被示好/被维护", affects="self", caused_by=actor,
                         intent=Intent.DELIBERATE, goal_impacts={"bond": 0.6 * delta},
                         novelty=0.4, pleasantness=0.6, public_setting=pub,
                         bond=BondInfo(delta=delta * (0.5 + 0.5 * max(0.0, att(actor))), sudden=sudden,
                                       romantic=flutter >= ROMANCE_FLOOR))]
            if t == "help":
                out.append(Event(C.ACHIEVEMENT, description="得到帮助", affects="self", caused_by=actor,
                                 intent=Intent.DELIBERATE, goal_impacts={"esteem": 0.3, "wealth": 0.3},
                                 pleasantness=0.4))
            return out
        if me == actor:
            return [Event(C.BOND, description="向对方示好", affects=target, caused_by="self",
                          goal_impacts={"bond": 0.3 * delta}, pleasantness=0.3,
                          bond=BondInfo(delta=0.3 * delta, sudden=False))]
        out = []
        rom = who.romance.get(actor, 0.0)
        if rom >= ROMANCE_FLOOR and romantic:
            # 应得感随对被示好者的好感：喜欢对方 → 觉得「她配」，嫉妒与恶意羡慕轻、失落为主；
            # 中立或讨厌 → 觉得「凭什么」，嫉妒为主（van de Ven 应得感分流）
            des = float(ev.get("deservedness", min(0.95, 0.4 + 0.6 * max(0.0, att(target)))))
            out.append(Event(C.COMPARISON, description="看到心动对象向别人示好", affects=target,
                             novelty=0.5, public_setting=pub, goal_impacts={"bond": -0.7 * rom},
                             pleasantness=-0.3 * rom,
                             social=SocialInfo(direction="up", deservedness=des, domain="relationship"),
                             bond=BondInfo(delta=0.3, sudden=False)))
            out.append(Event(C.LOSS, description="他的心思在别人身上", affects="self", caused_by=actor,
                             goal_impacts={"bond": -0.7 * rom}, pleasantness=-0.4 * rom,
                             reversibility=0.4, probability=1.0))
        else:
            # 旁观升温的强度随对两人的好感：讨厌其中任何一方就不「磕」
            fondness = min(max(0.0, att(actor)), max(0.0, att(target)))
            if fondness > 0.05:
                out.append(Event(C.BOND, description="旁观两人关系升温", affects=target, caused_by=actor,
                                 novelty=0.3, pleasantness=0.3,
                                 bond=BondInfo(delta=0.4 * fondness, sudden=pub > 0.4)))
        return out
    if t == "reject":
        if me == target:
            return [Event(C.BOND, description="被拒绝/断联", affects="self", caused_by=actor,
                          intent=Intent.DELIBERATE, goal_impacts={"bond": -0.7}, novelty=0.6,
                          pleasantness=-0.7, public_setting=pub, reversibility=0.5,
                          bond=BondInfo(delta=0.0, sudden=True, break_up=True))]
        return []
    if t == "reveal_identity":
        level = float(ev.get("level", 0.8))
        if me == actor:
            return [Event(C.ACHIEVEMENT, description="底牌亮出", affects="self", caused_by="self",
                          goal_impacts={"esteem": 0.7}, novelty=0.5, pleasantness=0.6,
                          effort=0.3, public_setting=pub)]
        looked_down = att(actor) < 0
        return [Event(C.NOVELTY, description="对方身份或实力曝光", affects=actor, caused_by=actor,
                      novelty=0.9, expectancy_violation=0.9 if looked_down else 0.6, insight=True,
                      goal_impacts={"esteem": -0.4} if looked_down else {},
                      aesthetic=AestheticInfo(skill=level, devotion=0.3 * max(0.0, who.romance.get(actor, 0.0))))]
    if t == "tease":
        if me in (actor, target):
            other = target if me == actor else actor
            return [Event(C.BODY, description="打闹玩笑", affects="self", caused_by=other,
                          pleasantness=0.4, novelty=0.3,
                          play=PlayInfo(level=float(ev.get("level", 0.5)), partnered=True))]
        return []
    if t == "exclude":
        if me == target:
            return [Event(C.BOND, description="被排挤", affects="self", caused_by=actor,
                          goal_impacts={"bond": -0.4}, novelty=0.3, pleasantness=-0.5,
                          public_setting=pub, bond=BondInfo(delta=0.0, excluded=float(ev.get("severity", 0.6))))]
        return []
    raise ValueError(f"不认识的关系事件类型：{t}")


def _update_relations(ev: dict, chars: dict[str, Character]) -> None:
    t, actor, target = ev["type"], ev.get("actor"), ev.get("target")
    tgt = chars.get(target) if target else None
    if tgt is None or not actor:
        return
    lk = tgt.profile.liking
    if t in ("bond_gesture", "help"):
        d = float(ev.get("delta", 0.5))
        lk[actor] = _clamp(lk.get(actor, 0.0) + 0.15 * d)
        if t == "bond_gesture" and ev.get("romantic", True):
            tgt.romance[actor] = _clamp(tgt.romance.get(actor, 0.0) + 0.1 * d, 0.0, 1.0)
    elif t == "humiliate":
        lk[actor] = _clamp(lk.get(actor, 0.0) - 0.2 * float(ev.get("severity", 0.6)))
    elif t == "reject":
        lk[actor] = _clamp(lk.get(actor, 0.0) - 0.2)


def run_cast(doc: dict, minutes_between_scenes: float = 30.0, expect_floor: float = 0.2) -> dict:
    chars = {d["id"]: character_from_spec(d) for d in doc["characters"]}
    engines = {cid: EmotionEngine(c.profile) for cid, c in chars.items()}
    scenes_out, hints = [], []
    for si, sc in enumerate(doc.get("scenes", [])):
        present = sc.get("present") or list(chars)
        for cid in chars:
            if si > 0:
                engines[cid].dynamics.tick(engines[cid].state, minutes_between_scenes)
        peaks: dict[str, dict[str, float]] = {cid: {} for cid in present}
        for ev in sc.get("events", []):
            for cid in present:
                if cid not in chars:
                    raise ValueError(f"场景 {sc.get('id')} 的在场人物 {cid} 没有档案")
                for e in perspective_events(ev, chars[cid], chars):
                    if ev["type"] != "custom":
                        # 书中人物经历的是真实后果：关掉「安全/虚构」框架（Event 默认 1.0 是给读者的），
                        # 否则当众羞辱会被评成良性违规而出「被逗乐」
                        e = replace(e, safety_frame=0.0)
                    res = engines[cid].process(e, dt_minutes=1.0)
                    for ep in res.episodes:
                        peaks[cid][ep.category] = max(peaks[cid].get(ep.category, 0.0), ep.intensity)
            _update_relations(ev, chars)
        per = {}
        for cid in present:
            top = sorted(peaks[cid].items(), key=lambda kv: kv[1], reverse=True)[:4]
            st = engines[cid].state
            per[cid] = {
                "top": [{"category": k, "zh": CATALOG[k].zh, "intensity": round(v, 3)} for k, v in top],
                "mood": round(st.mood.valence, 3),
                "liking": {k: round(v, 2) for k, v in chars[cid].profile.liking.items()},
                "romance": {k: round(v, 2) for k, v in chars[cid].romance.items()},
            }
        for exp in sc.get("expect", []):
            who = exp["who"]
            got = {c: round(peaks.get(who, {}).get(c, 0.0), 3) for c in exp["emotions"]}
            if who not in peaks or max(got.values(), default=0.0) < expect_floor:
                hints.append({
                    "code": "EMO_EXPECT_MISSING", "scene": sc.get("id"), "who": who,
                    "expected": got, "engineTop": per.get(who, {}).get("top", []),
                    "message": f"场景卡写「{who}」应有{'/'.join(CATALOG[c].zh for c in exp['emotions'] if c in CATALOG)}，"
                               "引擎按现有档案与事件算不出来：检查前面是否铺了好感/心动、她是否在场、动作是否当众。",
                })
        scenes_out.append({"id": sc.get("id"), "chapter": sc.get("chapter"), "characters": per})
    return {"version": "emotion-cast-report/1", "scenes": scenes_out, "hints": hints}
