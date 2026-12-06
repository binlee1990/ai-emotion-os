"""v1.0 叙事层：读入口、读者曲线、提示（每条提示配负例）、命令行。"""
from __future__ import annotations

import json
import subprocess
import sys

from emotion_os.narrative import Beat, CurveParams, beat_events, curve_report, load_beats, run_curve
from emotion_os.narrative.reader import REWARD, SURPRISE


def beats(*specs, **common) -> list[Beat]:
    out = []
    for i, s in enumerate(specs):
        if isinstance(s, str):
            s = {"primary": s}
        out.append(Beat(id=f"b{i + 1}", chapter=i + 1, **{**common, **s}))
    return out


def codes(report: dict) -> list[str]:
    return [h["code"] for h in report["hints"]]


# ---------------- 读入口 ----------------

def test_load_reference_library_shape():
    """参考库 chapters.json 的真实形状：没有 x 字段——感情推进与系统露角恒为假。"""
    doc = {"version": "reference-chapters/1", "records": {
        "1": {"n": 1, "primary": "bond", "secondary": [], "payoff": {"type": "relationship", "what": "..."},
              "hook": None, "major": {"type": "romance_milestone", "lane": "x", "what": "..."}, "oneLiner": "梗概"}}}
    b = load_beats(doc)[0]
    assert (b.primary, b.payoff, b.major, b.romance, b.system_decisive, b.label) == \
        ("bond", "relationship", "romance_milestone", False, False, "")


def test_load_reference_chapters_reads_tags_not_text():
    """拆书原始批次（带 x）的形状：读感情推进与系统露角。"""
    doc = {"version": "reference-chapters/1", "records": {
        "2": {"n": 2, "primary": "win", "secondary": ["bond"], "payoff": {"type": "status", "what": "某人被认可"},
              "hook": {"type": "threat", "what": "..."}, "major": None, "oneLiner": "梗概文字",
              "x": {"romance": [{"who": "甲", "stateChange": True}], "system": {"decisive": True}}},
        "1": {"n": 1, "primary": "setup", "secondary": [], "payoff": None, "hook": None, "major": None, "x": {}},
    }}
    arcs = {"arcs": [{"id": "a01", "chapters": [1, 2], "climax": {"chapter": 2}}]}
    bs = load_beats(doc, arcs, foreknowledge=0.4)
    assert [b.chapter for b in bs] == [1, 2]
    b = bs[1]
    assert (b.primary, b.payoff, b.hook, b.unit, b.romance, b.system_decisive, b.foreknowledge) == \
        ("win", "status", "threat", "a01", True, True, 0.4)
    assert b.label == ""          # 不读梗概


def test_null_foreknowledge_uses_default():
    doc = {"version": "emotion-beats/1", "foreknowledge": None, "beats": [{"id": "c1", "foreknowledge": None}]}
    assert load_beats(doc, foreknowledge=0.3)[0].foreknowledge == 0.3


def test_load_emotion_beats_and_range():
    doc = {"version": "emotion-beats/1", "foreknowledge": 0.8, "beats": [
        {"id": "c1", "chapter": 1, "primary": "conflict"}, {"id": "c2", "chapter": 2, "primary": "win", "payoff": "victory"}]}
    bs = load_beats(doc, chapter_range=(2, 2))
    assert [b.id for b in bs] == ["c2"] and bs[0].foreknowledge == 0.8


def test_unknown_format_rejected():
    import pytest
    with pytest.raises(ValueError):
        load_beats({"version": "something/9"})


# ---------------- 模板 ----------------

def test_every_primary_tag_expands():
    for tag in ("setup", "bet", "venture", "win", "conflict", "setback", "bond", "daily",
                "reveal", "climax", "aftermath", "transition"):
        assert beat_events(Beat(id="x", primary=tag, payoff="status")), tag


def test_blind_climax_uses_generic_conflict_and_win():
    names = [t.name for t in beat_events(Beat(id="x", primary="climax", payoff="victory"), frozenset({"climax"}))]
    assert "对决顶点" not in names and "对手施压" in names and "兑现·victory" in names


def test_payoff_expanded_once():
    """辅功能 win + 本章兑现：同一兑现只展开一次（否则同一刺激一章内计两次习惯化）。"""
    names = [t.name for t in beat_events(Beat(id="x", primary="bond", secondary=("win",), payoff="money"))]
    assert names.count("兑现·money") == 1
    names = [t.name for t in beat_events(Beat(id="x", primary="climax", secondary=("win",), payoff="victory"),
                                         frozenset({"climax"}))]
    assert names.count("兑现·victory") == 1


def test_blind_covers_secondary():
    """盲化也作用于辅功能：辅功能里的 climax 不展开高潮模板。"""
    names = [t.name for t in beat_events(Beat(id="x", primary="win", secondary=("climax",), payoff="victory"),
                                         frozenset({"climax"}))]
    assert "对决顶点" not in names and "逆境翻盘" not in names


def test_aha_is_surprise_not_reward():
    assert "aha" in SURPRISE and "aha" not in REWARD


# ---------------- 曲线机制 ----------------

def test_conflict_then_win_relieves():
    """对手施压后兑现：兑现章峰值来自解气/爽；没有施压的同类兑现只有高兴。"""
    primed = run_curve(beats("conflict", {"primary": "win", "payoff": "victory"}, foreknowledge=0.0))
    plain = run_curve(beats("daily", {"primary": "win", "payoff": "victory"}, foreknowledge=0.0))
    assert primed[1].reward_peak_category in ("jie_qi", "shuang")
    assert plain[1].reward_peak_category not in ("jie_qi", "shuang")


def test_rival_fall_needs_charge():
    """「对手失势」只在读者对对手有怒账时成立：没有对手就没有失势的人。"""
    lone = run_curve(beats({"primary": "win", "payoff": "status"}))
    assert "对手失势" not in lone[0].templates
    after = run_curve(beats("conflict", {"primary": "win", "payoff": "status"}))
    assert "对手失势" in after[1].templates


def test_habituation_recovers_over_chapters():
    """同样的暴露次数与间隔：开恢复的习惯化乘数高于关恢复（叙事层自发恢复）。"""
    seq = beats(*([{"primary": "win", "payoff": "money"}] + ["daily"] * 10) * 2
                + [{"primary": "win", "payoff": "money"}])
    on = run_curve(seq, CurveParams(habituation_recovery_chapters=8))
    off = run_curve(seq, CurveParams(habituation_recovery_chapters=1e12))
    assert on[-1].habituation > off[-1].habituation + 0.1


# ---------------- 提示：正例 + 负例 ----------------

def test_flat_hint_and_counter():
    flat = curve_report(beats(*(["transition"] * 7)))
    assert "EMO_FLAT" in codes(flat)
    lively = curve_report(beats(*(["transition", {"primary": "win", "payoff": "money"}] * 4)))
    assert "EMO_FLAT" not in codes(lively)


def test_suppression_hint_and_counter():
    held = curve_report(beats(*(["setback"] * 6), foreknowledge=0.0))
    assert "EMO_SUPPRESSION_LONG" in codes(held)
    released = curve_report(beats("setback", "setback", {"primary": "win", "payoff": "victory"},
                                  "setback", "setback", {"primary": "win", "payoff": "victory"}, foreknowledge=0.0))
    assert "EMO_SUPPRESSION_LONG" not in codes(released)


def test_fatigue_hint_and_counter():
    same = curve_report(beats(*([{"primary": "win", "payoff": "status"}] * 8)))
    assert "EMO_PAYOFF_FATIGUE" in codes(same)
    varied = curve_report(beats(*[{"primary": "win", "payoff": p} for p in
                                  ("status", "money", "relationship", "capability")] * 2))
    assert "EMO_PAYOFF_FATIGUE" not in codes(varied)


def test_unprimed_victory_hint_and_counter():
    bare = curve_report(beats({"primary": "win", "payoff": "victory"}))
    assert "EMO_PAYOFF_UNPRIMED" in codes(bare)
    primed = curve_report(beats("conflict", {"primary": "win", "payoff": "victory"}, foreknowledge=0.0))
    assert "EMO_PAYOFF_UNPRIMED" not in codes(primed)
    recognition = curve_report(beats({"primary": "win", "payoff": "status"}))   # 单纯被认可不查
    assert "EMO_PAYOFF_UNPRIMED" not in codes(recognition)
    cold_climax = curve_report(beats("daily", "climax"))                          # 高潮章自带施压不算铺垫
    assert "EMO_PAYOFF_UNPRIMED" in codes(cold_climax)
    warm_climax = curve_report(beats("conflict", "climax", foreknowledge=0.0))
    assert "EMO_PAYOFF_UNPRIMED" not in codes(warm_climax)


def test_weak_end_hint_and_counter():
    weak = curve_report(beats("conflict", {"primary": "win", "payoff": "victory"},
                              "transition", "transition", "transition", "transition", unit="u1"))
    assert "EMO_WEAK_END" in codes(weak)
    strong = curve_report(beats("transition", "transition", "conflict", "conflict",
                                {"primary": "win", "payoff": "victory"}, "aftermath", unit="u1"))
    assert "EMO_WEAK_END" not in codes(strong)


def test_report_shape_and_units():
    rep = curve_report(beats("setup", "conflict", {"primary": "win", "payoff": "status"}, unit="u1"),
                       CurveParams(minutes_per_chapter=6))
    assert rep["version"] == "emotion-curve/1"
    assert rep["units"][0]["unit"] == "u1" and rep["units"][0]["beats"] == ["b1", "b2", "b3"]
    assert {"reward", "surprise", "tension", "pull", "top", "templates"} <= set(rep["beats"][0])


# ---------------- 命令行 ----------------

def _cli(*args, cwd=None):
    return subprocess.run([sys.executable, "-m", "emotion_os", *args], capture_output=True,
                          text=True, encoding="utf-8", cwd=cwd)


def test_cli_curve_roundtrip(tmp_path):
    src = tmp_path / "beats.json"
    src.write_text(json.dumps({"version": "emotion-beats/1", "beats": [
        {"id": "c1", "chapter": 1, "primary": "conflict"},
        {"id": "c2", "chapter": 2, "primary": "win", "payoff": "victory"}]}, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "report.json"
    r = _cli("curve", str(src), "--out", str(out))
    assert r.returncode == 0, r.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["version"] == "emotion-curve/1" and len(rep["beats"]) == 2 and rep["engine"].startswith("ai-emotion-os")


def test_cli_bad_input_exit_2(tmp_path):
    src = tmp_path / "bad.json"
    src.write_text(json.dumps({"version": "nope/1"}), encoding="utf-8")
    r = _cli("curve", str(src))
    assert r.returncode == 2 and "输入错误" in r.stderr


def test_cli_sequences_and_vocabulary():
    r = _cli("sequences")
    assert r.returncode == 0 and json.loads(r.stdout)["version"] == "emotion-sequences/1"
    v = _cli("vocabulary")
    assert v.returncode == 0 and "conflict" in json.loads(v.stdout)["primary"]
