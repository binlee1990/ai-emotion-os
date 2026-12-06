"""都市题材事件词库：规划层功能标签 → 读者视角事件模板（v1.0）。

读者以主角为认同对象（affects="self" 指主角），对手、感情对象用固定角色键：
对手 ANTAGONIST、感情对象 PARTNER。模板只声明事件事实，情绪仍由评价器结合
读者画像产生（评价先行，架构合同 §1）。

标签口径与 novel-studio 的功能词表 v0（docs/reference/function-tags.md，都市重生
创业题材）一致：章主功能 13 类、章末钩子 6 类、兑现类型 5 类、major 里程碑。
各参数为工程设定值（自设，待标定），在 docs/narrative-layer.md 的「词库」一节逐条列出；
改动参数先在 scripts/validate_urban_curve.py 的开发书上量，再看留出书。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..core.event import AestheticInfo, BondInfo, Event, MoralInfo, PlayInfo, SocialInfo
from ..core.types import EventCategory as C
from ..core.types import Intent, TimeOrientation

ANTAGONIST = "对手"
PARTNER = "感情对象"

PRIMARY_TAGS = (
    "setup", "bet", "venture", "win", "conflict", "setback", "bond",
    "daily", "reveal", "climax", "aftermath", "transition", "other",
)
HOOK_TAGS = ("question", "threat", "anticipation", "reveal", "emotion", "none")
PAYOFF_TYPES = ("money", "status", "relationship", "capability", "victory")


@dataclass(frozen=True)
class Beat:
    """规划层的一拍：一章、一场或一个单元里的一个功能位。

    字段全部来自规划记录本身（功能标签、兑现、钩子、感情推进），不读正文。
    foreknowledge：读者握有对手不知道的底牌的程度（重生先知、隐藏账号、扮猪吃虎）；
    public：这一拍的冲突或兑现是否当众（None=按兑现类型取默认）。
    """

    id: str
    primary: str = "other"
    secondary: tuple[str, ...] = ()
    payoff: str | None = None
    hook: str | None = None
    major: str | None = None
    chapter: int | None = None
    unit: str | None = None
    romance: bool = False            # 本拍有感情状态真实变化（stateChange）
    system_decisive: bool = False    # 系统/金手指直接替主角决定结果
    foreknowledge: float = 0.5
    public: float | None = None
    antagonist: str = ANTAGONIST
    partner: str = PARTNER
    label: str = ""


@dataclass(frozen=True)
class TemplateEvent:
    name: str          # 模板名（中文，便于读报告）
    event: Event
    weight: float = 1.0
    requires_charge: bool = False   # 只在读者对对手还有怒账时成立（没有在场对手就没有失势的人）


def _w(x: float, k: float) -> float:
    return max(0.0, min(1.0, x * k))


def _public_default(b: Beat, base: float) -> float:
    return base if b.public is None else b.public


def win_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    """兑现胜利：按兑现类型取目标，打脸/对决附带对手失势的下行比较。"""
    effort = 0.2 if b.system_decisive else 0.65
    kind = b.payoff or "status"
    goals = {
        "money": {"wealth": 0.8},
        "status": {"esteem": 0.8},
        "relationship": {"bond": 0.6, "esteem": 0.2},
        "capability": {"craft": 0.7, "wealth": 0.3},
        "victory": {"esteem": 0.75},
    }[kind]
    goals = {g: _w(v, k) for g, v in goals.items()}
    adversarial = kind in ("status", "victory")
    ev = Event(
        C.ACHIEVEMENT, description=f"兑现：{kind}", affects="self", caused_by="self",
        intent=Intent.DELIBERATE, goal_impacts=goals, novelty=_w(0.6, k),
        pleasantness=_w(0.7, k), expectancy_violation=_w(0.55, k), probability=1.0,
        effort=effort, public_setting=_public_default(b, 0.8 if adversarial else 0.2),
        prior_adversity_resolved=kind == "victory",
        justice_restored=_w(0.75, k) if adversarial else 0.0,
        justice_target=b.antagonist if adversarial else None,
        stimulus_key=f"payoff:{kind}",
    )
    out = [TemplateEvent(f"兑现·{kind}", ev, k)]
    if kind == "relationship":
        out.append(TemplateEvent("兑现·关系回报", Event(
            C.BOND, description="关系回报", affects="self", caused_by=b.partner,
            intent=Intent.DELIBERATE, goal_impacts={"bond": _w(0.5, k)}, pleasantness=_w(0.6, k),
            bond=BondInfo(delta=_w(0.5, k), sudden=False, romantic=b.romance),
            stimulus_key="payoff:relationship:bond"), k))
    if adversarial:
        out.append(TemplateEvent("对手失势", Event(
            C.COMPARISON, description="对手当场失势", affects=b.antagonist,
            novelty=_w(0.6, k), pleasantness=_w(0.4, k), probability=1.0,
            social=SocialInfo(direction="down", deservedness=0.8, domain="status"),
            stimulus_key="payoff:对手失势"), k, requires_charge=True))
    return out


def conflict_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    """冲突加码：对手施压/看轻——义愤记账；有底牌时憋屈转看戏（R-APP-18）。"""
    return [TemplateEvent("对手施压", Event(
        C.VIOLATION, description="对手施压或当众看轻", affects="self", caused_by=b.antagonist,
        intent=Intent.DELIBERATE, goal_impacts={"esteem": -_w(0.5, k)}, novelty=_w(0.45, k),
        pleasantness=-_w(0.5, k), expectancy_violation=_w(0.35, k), probability=1.0,
        control_hint=0.35, public_setting=_public_default(b, 0.5),
        moral=MoralInfo(severity=_w(0.55, k), victim="self", violator=b.antagonist),
        foreknowledge=b.foreknowledge, stimulus_key="conflict"), k)]


def setback_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("挫折受损", Event(
        C.FRUSTRATION, description="主角受损或陷入危机", affects="self", caused_by=b.antagonist,
        intent=Intent.UNKNOWN, goal_impacts={"esteem": -_w(0.5, k), "wealth": -_w(0.5, k)},
        novelty=_w(0.5, k), pleasantness=-_w(0.6, k), expectancy_violation=_w(0.5, k),
        probability=1.0, control_hint=0.3, reversibility=0.6, stimulus_key="setback"), k)]


def bond_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    milestone = b.major == "romance_milestone"
    delta = 0.8 if milestone else 0.45
    return [TemplateEvent("关系推进" + ("·里程碑" if milestone else ""), Event(
        C.BOND, description="关系状态真实变化", affects="self", caused_by=b.partner,
        intent=Intent.DELIBERATE, goal_impacts={"bond": _w(0.6, k)}, novelty=_w(0.4, k),
        pleasantness=_w(0.65, k), probability=1.0,
        bond=BondInfo(delta=_w(delta, k), sudden=milestone, romantic=b.romance or milestone),
        stimulus_key="bond"), k)]


def daily_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("日常质感", Event(
        C.BODY, description="校园或生活日常", affects="self", caused_by=None,
        goal_impacts={"bond": _w(0.15, k)}, novelty=_w(0.12, k), pleasantness=_w(0.3, k),
        probability=1.0, play=PlayInfo(level=_w(0.35, k), partnered=True),
        stimulus_key="daily"), k)]


def setup_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("铺垫布局", Event(
        C.NOVELTY, description="收集信息、做计划", affects="self", caused_by="self",
        goal_impacts={"wealth": _w(0.3, k), "esteem": _w(0.2, k)}, novelty=_w(0.2, k),
        pleasantness=_w(0.15, k), probability=0.6, time_orientation=TimeOrientation.FUTURE,
        stimulus_key="setup"), k)]


def bet_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("先手下注", Event(
        C.NOVELTY, description="凭前世记忆或信息差下注", affects="self", caused_by="self",
        intent=Intent.DELIBERATE, goal_impacts={"wealth": _w(0.6, k), "esteem": _w(0.3, k)},
        novelty=_w(0.45, k), pleasantness=_w(0.3, k), expectancy_violation=_w(0.3, k),
        probability=0.6 + 0.35 * b.foreknowledge, time_orientation=TimeOrientation.FUTURE,
        stimulus_key="bet"), k)]


def venture_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("事业推进", Event(
        C.ACHIEVEMENT, description="谈成、开张、获批、招到人", affects="self", caused_by="self",
        intent=Intent.DELIBERATE, goal_impacts={"wealth": _w(0.45, k), "craft": _w(0.3, k)},
        novelty=_w(0.35, k), pleasantness=_w(0.45, k), probability=1.0,
        effort=0.2 if b.system_decisive else 0.6, stimulus_key="venture"), k)]


def reveal_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("揭示反转", Event(
        C.NOVELTY, description="新信息改变对局势的理解", affects="self", caused_by=None,
        goal_impacts={"curiosity": _w(0.5, k)}, novelty=_w(0.8, k), pleasantness=_w(0.2, k),
        expectancy_violation=_w(0.7, k), probability=1.0, insight=True,
        stimulus_key="reveal"), k)]


def climax_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    """高潮对决：先逼到顶点的威胁，再逆境翻盘（兴奋转移放大，R-DYN-03）。"""
    threat = TemplateEvent("对决顶点", Event(
        C.THREAT, description="大对决到达顶点", affects="self", caused_by=b.antagonist,
        intent=Intent.DELIBERATE, goal_impacts={"esteem": -_w(0.6, k)}, novelty=_w(0.6, k),
        pleasantness=-_w(0.5, k), expectancy_violation=_w(0.5, k), probability=0.7,
        urgency=_w(0.85, k), control_hint=0.4,
        moral=MoralInfo(severity=_w(0.5, k), victim="self", violator=b.antagonist),
        foreknowledge=b.foreknowledge, stimulus_key="climax:threat"), k)
    win = Event(
        C.ACHIEVEMENT, description="逆境翻盘", affects="self", caused_by="self",
        intent=Intent.DELIBERATE, goal_impacts={"esteem": _w(0.9, k)}, novelty=_w(0.85, k),
        pleasantness=_w(0.9, k), expectancy_violation=_w(0.8, k), probability=1.0,
        urgency=_w(0.8, k), effort=0.3 if b.system_decisive else 0.9,
        prior_adversity_resolved=True, justice_restored=_w(0.85, k),
        justice_target=b.antagonist, public_setting=_public_default(b, 0.8),
        stimulus_key="climax:win")
    return [threat, TemplateEvent("逆境翻盘", win, k)]


def aftermath_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("余波收束", Event(
        C.ACHIEVEMENT, description="分配战果、情绪回落", affects="self", caused_by="self",
        goal_impacts={"esteem": _w(0.25, k), "wealth": _w(0.2, k)}, novelty=_w(0.1, k),
        pleasantness=_w(0.5, k), probability=1.0, stimulus_key="aftermath"), k)]


def transition_events(b: Beat, k: float = 1.0) -> list[TemplateEvent]:
    return [TemplateEvent("过渡跳时", Event(
        C.NOVELTY, description="时间或舞台切换", affects="self", novelty=_w(0.25, k),
        probability=1.0, stimulus_key="transition"), k)]


PRIMARY_TEMPLATES = {
    "setup": setup_events, "bet": bet_events, "venture": venture_events,
    "win": win_events, "conflict": conflict_events, "setback": setback_events,
    "bond": bond_events, "daily": daily_events, "reveal": reveal_events,
    "climax": climax_events, "aftermath": aftermath_events,
    "transition": transition_events,
}


def hook_events(b: Beat) -> list[TemplateEvent]:
    """章末钩子：留给下一章的牵引（前景/悬念/好奇）。"""
    h = b.hook
    if h == "question":
        ev = Event(C.NOVELTY, description="钩子·悬念问题", affects="self",
                   goal_impacts={"curiosity": 0.45}, novelty=0.6, probability=0.5,
                   time_orientation=TimeOrientation.FUTURE, stimulus_key="hook:question")
    elif h == "threat":
        ev = Event(C.THREAT, description="钩子·危机将至", affects="self", caused_by=b.antagonist,
                   intent=Intent.DELIBERATE, goal_impacts={"esteem": -0.45}, novelty=0.5,
                   probability=0.7, urgency=0.6, control_hint=0.45,
                   time_orientation=TimeOrientation.FUTURE, stimulus_key="hook:threat")
    elif h == "anticipation":
        ev = Event(C.NOVELTY, description="钩子·期待兑现", affects="self",
                   goal_impacts={"esteem": 0.5, "wealth": 0.3}, novelty=0.35, probability=0.8,
                   time_orientation=TimeOrientation.FUTURE, stimulus_key="hook:anticipation")
    elif h == "reveal":
        ev = Event(C.NOVELTY, description="钩子·反转揭示", affects="self",
                   goal_impacts={"curiosity": 0.5}, novelty=0.75, expectancy_violation=0.6,
                   probability=0.6, insight=True, stimulus_key="hook:reveal")
    elif h == "emotion":
        ev = Event(C.BOND, description="钩子·情绪余韵", affects="self", caused_by=b.partner,
                   goal_impacts={"bond": 0.25}, pleasantness=0.3,
                   bond=BondInfo(delta=0.25, sudden=False, romantic=b.romance),
                   stimulus_key="hook:emotion")
    else:
        return []
    return [TemplateEvent(f"钩子·{h}", ev, 1.0)]


def beat_events(b: Beat, blind: frozenset[str] = frozenset()) -> list[TemplateEvent]:
    """一拍的事件序列：辅功能（权重 0.5）→ 主功能 → 里程碑补充 → 章末钩子。

    blind：把这些功能标签（主功能与辅功能都算）按「冲突+兑现」的通用组合处理——验证时
    用来避免标签泄漏（例如 climax 标签本身就近乎答案）。
    兑现只展开一次：主功能或辅功能里已有 win/climax（或被盲化成冲突+兑现）时，不再补展开 payoff。
    """
    seq: list[TemplateEvent] = []

    def pays(tag: str) -> bool:
        return tag in ("win", "climax") or tag in blind

    primary = b.primary
    primary_pays = pays(primary)

    def expand(tag: str, k: float, paid_already: bool) -> list[TemplateEvent]:
        if tag in blind:      # 盲化：冲突 +（别处还没兑现时）兑现
            return conflict_events(b, k) + ([] if paid_already else win_events(b, k))
        fn = PRIMARY_TEMPLATES.get(tag)
        return fn(b, k) if fn is not None else []

    paid = False
    for tag in b.secondary:
        if tag == primary or (tag == "win" and primary_pays):
            continue          # 主功能已兑现：辅功能的 win 不再重复展开同一兑现
        seq += expand(tag, 0.5, paid or primary_pays)
        paid = paid or pays(tag)
    seq += expand(primary, 1.0, paid)
    paid = paid or primary_pays
    if b.payoff and not paid:
        seq += win_events(b, 0.6)       # 非 win 章也可能带兑现（如 bond 章的关系回报）
    if b.romance and primary != "bond":
        seq += bond_events(b, 0.6)
    if b.major == "level_up":
        seq.append(TemplateEvent("里程碑·升级", Event(
            C.ACHIEVEMENT, description="能力或档位提升", affects="self", caused_by="self",
            goal_impacts={"craft": 0.6}, novelty=0.5, pleasantness=0.5, probability=1.0,
            effort=0.2 if b.system_decisive else 0.5, stimulus_key="major:level_up"), 1.0))
    seq += hook_events(b)
    return seq


def vocabulary() -> dict:
    """词库清单（给规划者与报告读）：每个标签展开成哪些模板事件。"""
    probe = Beat(id="probe", payoff="status")
    out: dict = {"primary": {}, "hook": {}, "payoff": {}}
    for tag, fn in PRIMARY_TEMPLATES.items():
        out["primary"][tag] = [t.name for t in fn(probe)]
    for h in HOOK_TAGS:
        out["hook"][h] = [t.name for t in hook_events(Beat(id="probe", hook=h))]
    for p in PAYOFF_TYPES:
        out["payoff"][p] = [t.name for t in win_events(Beat(id="probe", payoff=p))]
    return out


__all__ = [
    "ANTAGONIST", "PARTNER", "Beat", "TemplateEvent", "beat_events", "vocabulary",
    "PRIMARY_TAGS", "HOOK_TAGS", "PAYOFF_TYPES", "AestheticInfo",
]
