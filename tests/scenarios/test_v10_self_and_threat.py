"""v1.0 人物样张批注带出的三处核心修正（成对断言，每条配反例）。

1. 自己是违规者：出内疚/羞耻，不对自己生义愤、道德厌恶；他人违规照常义愤。
2. 尚未发生且不确定的威胁：焦虑为主，愤怒族（挫败、憋屈）按概率折减；已发生的伤害照常。
3. 上头：真实处境里恐惧/焦虑占主导、或 wanting 来自义愤等讨回型情绪时不报；
   安全框架内的连续钩子照常（见 test_shortdrama_loop 正例）。
"""
from __future__ import annotations

from emotion_os import AgentProfile, EmotionEngine, Event, EventCategory, Goal, MoralInfo
from emotion_os.core.types import TimeOrientation


def agent() -> AgentProfile:
    return AgentProfile(agent_id="x", goals={"esteem": Goal("esteem", "", 0.7), "bond": Goal("bond", "", 0.6),
                                             "justice": Goal("justice", "", 0.6)})


def acts(ev: Event) -> dict[str, float]:
    return {ep.category: ep.intensity for ep in EmotionEngine(agent()).process(ev).episodes}


def wrong(caused_by: str, violator: str) -> Event:
    return Event(EventCategory.VIOLATION, affects="乙", caused_by=caused_by, goal_impacts={"bond": -0.4},
                 pleasantness=-0.4, safety_frame=0.0, public_setting=0.8,
                 moral=MoralInfo(severity=0.6, victim="乙", violator=violator))


def test_own_wrongdoing_guilt_not_indignation():
    own = acts(wrong("self", "self"))
    assert own.get("guilt", 0) > 0.2 and own.get("shame", 0) > 0.2
    assert own.get("indignation", 0) == 0 and own.get("moral_disgust", 0) == 0


def test_others_wrongdoing_still_indignation():
    other = acts(wrong("甲", "甲"))
    assert other.get("indignation", 0) > 0.3 and other.get("guilt", 0) == 0


def threat(p: float, orient: TimeOrientation) -> Event:
    return Event(EventCategory.THREAT, affects="self", goal_impacts={"esteem": -0.8}, probability=p,
                 control_hint=0.15, time_orientation=orient, pleasantness=-0.5, novelty=0.2, safety_frame=0.0)


def test_uncertain_future_threat_is_anxiety_not_frustration():
    fut = acts(threat(0.6, TimeOrientation.FUTURE))
    assert fut.get("anxiety", 0) > 0.3
    assert fut.get("bie_qu", 0) < 0.3 and fut.get("frustration", 0) < 0.3


def test_present_harm_keeps_anger_family():
    now = acts(threat(1.0, TimeOrientation.PRESENT))
    fut = acts(threat(0.6, TimeOrientation.FUTURE))
    assert now.get("frustration", 0) > fut.get("frustration", 0) + 0.3


def test_no_shang_tou_when_frightened_in_real_life():
    eng = EmotionEngine(agent())
    eng.process(wrong("甲", "甲"))
    eng.process(threat(0.6, TimeOrientation.FUTURE), dt_minutes=1.0)
    eng.process(wrong("self", "self"), dt_minutes=1.0)
    assert eng.state.activation("shang_tou") == 0
