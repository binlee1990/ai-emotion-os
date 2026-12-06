"""都市爽点序列库（v1.0）：都市/校园/重生题材常见的爽点套路 → 读者视角事件序列，引擎真算。

与 examples/generate_visualization.py 的 12 个通用爽点并列：通用库偏玄幻/短剧（宴会、神器、
宗门），本库只收都市重生文高频套路。每条带「签名」——引擎跑完应出现的关键类别，
场景测试（tests/scenarios/test_urban_sequences.py）逐条断言。签名是机制主张，不是统计结论。
"""
from __future__ import annotations

from dataclasses import dataclass

from ..core.agent import AgentProfile
from ..core.event import AestheticInfo, BondInfo, Event, MoralInfo, PlayInfo, SocialInfo
from ..core.types import EventCategory as C
from ..core.types import Intent, TimeOrientation
from ..engine import EmotionEngine
from ..generation.catalog import CATALOG
from .reader import urban_reader

V = "看不起他的人"


@dataclass(frozen=True)
class Sequence:
    name: str
    family: str
    note: str
    steps: tuple[tuple[str, Event], ...]
    signature: tuple[str, ...]       # 应出现（峰值 ≥ 0.2）的类别
    absent: tuple[str, ...] = ()     # 不应出现（峰值 < 0.2）的类别——对比型主张


def _humiliate(desc: str, sev: float = 0.6, fk: float = 0.0, public: float = 0.8) -> Event:
    return Event(C.VIOLATION, description=desc, affects="self", caused_by=V, intent=Intent.DELIBERATE,
                 goal_impacts={"esteem": -0.6}, novelty=0.4, pleasantness=-0.6, control_hint=0.3,
                 public_setting=public, foreknowledge=fk,
                 moral=MoralInfo(severity=sev, victim="self", violator=V))


def _comeuppance(desc: str, goal: str = "esteem", effort: float = 0.6) -> Event:
    return Event(C.ACHIEVEMENT, description=desc, affects="self", caused_by="self",
                 intent=Intent.DELIBERATE, goal_impacts={goal: 0.85, "esteem": 0.6}, novelty=0.8,
                 pleasantness=0.8, expectancy_violation=0.8, effort=effort, public_setting=0.9,
                 justice_restored=0.85, justice_target=V)


def _face(desc: str) -> Event:
    return Event(C.COMPARISON, description=desc, affects=V, novelty=0.7, pleasantness=0.5,
                 social=SocialInfo(direction="down", deservedness=0.85, domain="status"))


SEQUENCES: tuple[Sequence, ...] = (
    Sequence("同学聚会打脸", "打脸系", "被当众嘲穷（憋屈记账）→ 实力或资产曝光 → 嘲讽者变脸：憋屈释放出爽，怒账出解气。",
             (("同学聚会上被当众嘲笑混得差", _humiliate("同学聚会上被当众嘲笑混得差")),
              ("当场结账、豪车来接", _comeuppance("当场结账、豪车来接", "wealth")),
              ("嘲讽者脸色发白", _face("嘲讽者脸色发白"))),
             signature=("bie_qu", "jie_qi", "shuang", "schadenfreude")),
    Sequence("扮猪吃虎·重生先知", "身份系", "读者与主角都知道底牌：被看轻时憋屈折减、出「看戏」；兑现照样解气。",
             (("班主任当众断言他考不上", _humiliate("班主任当众断言他考不上", fk=0.9)),
              ("成绩揭晓年级第一", _comeuppance("成绩揭晓年级第一", "craft"))),
             signature=("kan_xi", "jie_qi")),   # 屈辱只是折减不是归零：对比断言见场景测试
    Sequence("亲戚看不起·父母扬眉吐气", "家庭系", "亲戚轻视父母 → 主角让父母风光：我所助之人得好（欣慰）+ 解气。",
             (("年夜饭上亲戚讥讽他父母", Event(C.VIOLATION, description="亲戚讥讽父母", affects="父母",
                                            caused_by=V, intent=Intent.DELIBERATE, novelty=0.4, public_setting=0.7,
                                            goal_impacts={"bond": -0.5}, pleasantness=-0.5,
                                            moral=MoralInfo(severity=0.6, victim="父母", violator=V))),
              ("给父母换了新房", Event(C.ACHIEVEMENT, description="父母住进新房", affects="父母", caused_by="self",
                                      intent=Intent.DELIBERATE, goal_impacts={"bond": 0.8}, pleasantness=0.8,
                                      novelty=0.6, justice_restored=0.7, justice_target=V))),
             signature=("indignation", "naches", "jie_qi")),
    Sequence("前世遗憾弥补", "重生系", "前世错过/失去（不可逆，反刍）→ 这一世护住：失而复得的解脱与被感动。",
             (("想起前世她在雨夜离开再没回来", Event(C.LOSS, description="前世的失去", affects="self",
                                                 goal_impacts={"bond": -0.8}, pleasantness=-0.7, reversibility=0.0,
                                                 time_orientation=TimeOrientation.PAST)),
              ("这一世在那个雨夜拉住了她", Event(C.BOND, description="这一世护住了", affects="self", caused_by="青梅",
                                              intent=Intent.DELIBERATE, goal_impacts={"bond": 0.8}, novelty=0.7,
                                              pleasantness=0.8, prior_threat_resolved=True,
                                              bond=BondInfo(delta=0.8, sudden=True, romantic=True)))),
             signature=("sadness", "kama_muta", "heart_flutter")),
    Sequence("系统到账", "金手指系", "前世资产凭空到账：低努力的大收获——高兴与自负，而非靠努力的自豪（R-APP-13）。",
             (("成就点过档，前世仓库解锁", Event(C.ACHIEVEMENT, description="资产到账", affects="self", caused_by="self",
                                              goal_impacts={"wealth": 0.9}, novelty=0.8, pleasantness=0.8,
                                              expectancy_violation=0.7, effort=0.1)),),
             signature=("joy", "excitement", "ao_man")),
    Sequence("靠本事翻身", "成长系", "同样的大收获靠熬夜刷题换来：自豪与成就感，自负归零（与「系统到账」对照）。",
             (("熬了三个月，模拟考冲进前十", Event(C.ACHIEVEMENT, description="苦熬换来的成绩", affects="self",
                                               caused_by="self", goal_impacts={"craft": 0.9}, novelty=0.6,
                                               pleasantness=0.8, expectancy_violation=0.5, effort=0.9,
                                               prior_adversity_resolved=True)),),
             signature=("pride", "accomplishment", "fiero"), absent=("ao_man",)),
    Sequence("修罗场", "感情系", "两位女主同场较劲：读者是旁观者——主调是磕到了与心动；乐子（良性违规）与替代性尴尬"
             "引擎只给到 0.14 左右，较劲越凶越强，未进签名。",
             (("青梅当着学妹的面挽住他", Event(C.BOND, description="青梅挽住他", affects="青梅", caused_by="青梅",
                                            novelty=0.7, pleasantness=0.5,
                                            bond=BondInfo(delta=0.6, sudden=True, romantic=True))),
              ("学妹笑着递上便当，空气凝固", Event(C.VIOLATION, description="同场较劲", affects="学妹", caused_by="学妹",
                                               novelty=0.8, pleasantness=0.3,
                                               moral=MoralInfo(severity=0.3, victim="青梅", violator="学妹")))),
             signature=("ke_dao", "heart_flutter")),
    Sequence("女主当众维护", "感情系", "他被看轻时她站出来：被维护的骤增联结——被感动、心动（护短型糖点）。",
             (("被当众看轻", _humiliate("被当众看轻", sev=0.5)),
              ("同桌站起来替他说话", Event(C.BOND, description="她当众维护", affects="self", caused_by="同桌",
                                         intent=Intent.DELIBERATE, goal_impacts={"bond": 0.7}, novelty=0.8,
                                         pleasantness=0.8, public_setting=0.8,
                                         bond=BondInfo(delta=0.75, sudden=True, romantic=True)))),
             signature=("kama_muta", "heart_flutter", "gratitude")),
    Sequence("前任后悔", "情感系", "被甩（社会疼痛）→ 逆袭后前任回头被拒：主调是解气；读者对前任的厌恶设得轻（-0.3），"
             "幸灾乐祸只有 0.17，未进签名——前任写得越可恨，这一拍越接近打脸。",
             (("高三被她当众甩了", Event(C.BOND, description="被甩", affects="self", caused_by="前任",
                                       intent=Intent.DELIBERATE, goal_impacts={"bond": -0.7}, pleasantness=-0.7,
                                       public_setting=0.6, reversibility=0.5,
                                       moral=MoralInfo(severity=0.5, victim="self", violator="前任"),
                                       bond=BondInfo(delta=0.0, sudden=True, break_up=True))),
              ("一年后她红着眼回来找他", Event(C.COMPARISON, description="前任后悔", affects="前任", novelty=0.7,
                                             social=SocialInfo(direction="down", deservedness=0.8),
                                             justice_restored=0.6, justice_target="前任"))),
             signature=("heartbreak", "jie_qi")),
    Sequence("先知下注", "金手指系", "凭前世记忆押注被众人笑 → 结果揭晓：看戏 → 解气；优越感只有 0.18，未进签名。",
             (("押上全部积蓄被全班笑傻", _humiliate("押注被笑", sev=0.4, fk=0.95, public=0.7)),
              ("消息出来，全部翻倍", _comeuppance("押注翻倍", "wealth", effort=0.3)),
              ("笑他的人闭了嘴", _face("笑他的人闭了嘴"))),
             signature=("kan_xi", "jie_qi")),
    Sequence("暗中护家", "重生系", "前世父亲病倒（敏感化线索）→ 这一世提前送医：威胁解除的解脱 + 破防。",
             (("父亲咳嗽，和前世病倒前一模一样", Event(C.THREAT, description="前世悲剧的前兆", affects="self",
                                                   goal_impacts={"bond": -0.9}, probability=0.7, urgency=0.8,
                                                   pleasantness=-0.7, stimulus_key="父亲病倒")),
              ("检查结果出来，发现得早", Event(C.ACHIEVEMENT, description="提前送医", affects="self", caused_by="self",
                                             goal_impacts={"bond": 0.9}, pleasantness=0.8, novelty=0.6,
                                             effort=0.6, prior_threat_resolved=True))),
             signature=("anxiety", "relief")),
    Sequence("校园日常·打闹", "日常系", "同桌间的打闹：玩闹欢腾的低强度正向——日常章的情绪底色（重复会习惯化）。",
             (("课间和同桌抢一包辣条", Event(C.BODY, description="课间打闹", affects="self", caused_by="同桌",
                                           pleasantness=0.4, novelty=0.3, play=PlayInfo(level=0.6))),),
             signature=("play_joy",)),
)


def run_sequence(seq: Sequence, reader: AgentProfile | None = None) -> dict:
    eng = EmotionEngine(reader or urban_reader(antagonist=V))
    if reader is None:
        eng.agent.liking.update({V: -0.7, "前任": -0.3, "父母": 0.9, "青梅": 0.6, "学妹": 0.5, "同桌": 0.6})
        eng.agent.sensitized_keys.add("父亲病倒")
    peaks: dict[str, float] = {}
    steps = []
    for label, ev in seq.steps:
        res = eng.process(ev, dt_minutes=2.0)
        acts = {ep.category: ep.intensity for ep in res.episodes}
        for k, v in acts.items():
            peaks[k] = max(peaks.get(k, 0.0), v)
        top = sorted(acts.items(), key=lambda kv: kv[1], reverse=True)[:4]
        steps.append({"label": label, "top": [{"category": k, "zh": CATALOG[k].zh, "intensity": round(v, 3)} for k, v in top]})
    return {
        "name": seq.name, "family": seq.family, "note": seq.note, "steps": steps,
        "signature": {k: round(peaks.get(k, 0.0), 3) for k in seq.signature},
        "absent": {k: round(peaks.get(k, 0.0), 3) for k in seq.absent},
        "peaks": {k: round(v, 3) for k, v in sorted(peaks.items(), key=lambda kv: -kv[1])[:8]},
        "allPeaks": {k: round(v, 3) for k, v in sorted(peaks.items())},
    }


def run_all() -> dict:
    return {"version": "emotion-sequences/1", "sequences": [run_sequence(s) for s in SEQUENCES]}
