"""v1.0 看戏/坐等打脸（grammar R-APP-18 的 formal_check 承载）。

主体握有对方不知道的底牌（foreknowledge：重生先知、隐藏账号、扮猪吃虎）时，
他人施加的贬低：憋屈/屈辱/委屈折减，义愤照常记账，新增前景类「看戏」。
"""
from __future__ import annotations

from emotion_os import AgentProfile, EmotionEngine, Event, EventCategory, Goal, Intent, MoralInfo


def agent(liking: float = -0.7) -> AgentProfile:
    return AgentProfile(
        agent_id="kx",
        goals={"esteem": Goal("esteem", "", 0.8), "justice": Goal("justice", "", 0.75)},
        liking={"villain": liking},
    )


def mock(fk: float) -> Event:
    return Event(EventCategory.VIOLATION, affects="self", caused_by="villain", intent=Intent.DELIBERATE,
                 goal_impacts={"esteem": -0.5}, pleasantness=-0.5, control_hint=0.3, public_setting=0.8,
                 moral=MoralInfo(severity=0.6, victim="self", violator="villain"), foreknowledge=fk)


def acts(res) -> dict[str, float]:
    return {ep.category: ep.intensity for ep in res.episodes}


def payoff() -> Event:
    return Event(EventCategory.ACHIEVEMENT, affects="self", caused_by="self", intent=Intent.DELIBERATE,
                 goal_impacts={"esteem": 0.8}, pleasantness=0.8, novelty=0.7,
                 justice_restored=0.8, justice_target="villain")


class TestKanXi:
    def test_foreknowledge_yields_kan_xi(self):
        """正例：有底牌被当众看轻 → 看戏出场。"""
        a = acts(EmotionEngine(agent()).process(mock(0.9)))
        assert a.get("kan_xi", 0) > 0.3

    def test_no_foreknowledge_no_kan_xi(self):
        """反例：没有底牌 → 不出看戏，憋屈与屈辱照常。"""
        a = acts(EmotionEngine(agent()).process(mock(0.0)))
        assert a.get("kan_xi", 0) == 0
        assert a.get("bie_qu", 0) > 0.4 and a.get("qu_ru", 0) > 0.5

    def test_foreknowledge_dampens_suppression(self):
        """对比：同一嘲讽，有底牌时憋屈、屈辱、委屈都更低。"""
        lo, hi = acts(EmotionEngine(agent()).process(mock(0.9))), acts(EmotionEngine(agent()).process(mock(0.0)))
        for k in ("bie_qu", "qu_ru", "wei_yuan"):
            assert lo.get(k, 0) < hi.get(k, 0) * 0.75, k

    def test_charge_kept_so_payoff_still_relieves(self):
        """怒账照常记：底牌不吞掉后续兑现的解气（R-APP-02 链不断）。"""
        eng = EmotionEngine(agent())
        eng.process(mock(0.9))
        assert eng.state.charges.get("villain", 0) > 0.3
        assert acts(eng.process(payoff(), dt_minutes=2.0)).get("jie_qi", 0) > 0.5

    def test_disliked_violator_stronger(self):
        """对方越被厌恶，看戏越强（情感倾向理论：对厌恶角色应得厄运的预期享受）。"""
        hate = acts(EmotionEngine(agent(-0.9)).process(mock(0.9))).get("kan_xi", 0)
        neutral = acts(EmotionEngine(agent(0.0)).process(mock(0.9))).get("kan_xi", 0)
        assert hate > neutral * 1.5 > 0

    def test_requires_violator(self):
        """没有施加者就不是「他人施加的贬低」：不出看戏，也不折减。"""
        from dataclasses import replace
        ev = replace(mock(0.9), caused_by=None, moral=MoralInfo(severity=0.6, victim="self", violator=None))
        base = replace(ev, foreknowledge=0.0)
        a, b = acts(EmotionEngine(agent()).process(ev)), acts(EmotionEngine(agent()).process(base))
        assert a.get("kan_xi", 0) == 0 and a.get("bie_qu", 0) == b.get("bie_qu", 0)

    def test_irreversible_harm_not_dampened(self):
        """不可逆伤害（reversibility<0.35）不因底牌折减、不出看戏——那是仇恨的地盘。"""
        from dataclasses import replace
        ev = replace(mock(0.9), reversibility=0.0)
        a, b = acts(EmotionEngine(agent()).process(ev)), acts(EmotionEngine(agent()).process(replace(ev, foreknowledge=0.0)))
        assert a.get("kan_xi", 0) == 0 and a.get("bie_qu", 0) == b.get("bie_qu", 0)

    def test_kan_xi_not_ambivalence(self):
        """看戏与义愤同指施加者、方向一致：不报矛盾（pass2 计算，不进 ambivalence 正侧）。"""
        a = acts(EmotionEngine(agent()).process(mock(0.9)))
        assert a.get("ambivalence", 0) < 0.2
