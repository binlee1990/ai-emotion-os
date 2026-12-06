"""v1.0 人物情绪与感情线：同一关系动作按视角分发，好感/心动底子决定反应。"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from emotion_os.narrative.cast import run_cast


def cast(scenes, **chars):
    base = {
        "主角": {"goals": {"esteem": 0.6, "bond": 0.6, "justice": 0.6}, "foreknowledge": 0.9, "liking": {"甲": -0.5}},
        "青梅": {"liking": {"主角": 0.6}, "romance": {"主角": 0.5}},
        "学委": {"liking": {"主角": 0.3}, "romance": {"主角": 0.3}},
        "路人": {"liking": {"主角": 0.0}},
        "甲": {"liking": {"主角": -0.4}},
    }
    base.update(chars)
    return {"version": "emotion-cast/1",
            "characters": [{"id": k, **v} for k, v in base.items()], "scenes": scenes}


def peak(report, scene, who, cat):
    top = report["scenes"][scene]["characters"][who]["top"]
    return next((t["intensity"] for t in top if t["category"] == cat), 0.0)


def peaks_of(scene_events, who, present=None, **chars):
    """跑一个场景，取 who 的全部峰值（不止 top4）——借 expect 机制读。"""
    from emotion_os.generation.catalog import CATALOG
    doc = cast([{"id": "s", "present": present or ["主角", "青梅", "学委", "路人", "甲"],
                 "events": scene_events,
                 "expect": [{"who": who, "emotions": list(CATALOG)}]}], **chars)
    rep = run_cast(doc, expect_floor=2.0)        # 门槛 >1：必报提示，提示里带全部类别峰值
    return rep["hints"][0]["expected"]


GESTURE = [{"type": "bond_gesture", "actor": "主角", "target": "学委", "public": 0.6, "delta": 0.6}]


def test_rival_with_romance_gets_jealous():
    p = peaks_of(GESTURE, "青梅")
    assert p["jealousy"] > 0.25


def test_bystander_without_romance_not_jealous():
    p = peaks_of(GESTURE, "路人")
    assert p["jealousy"] == 0


def test_target_flutter_depends_on_romance():
    with_crush = peaks_of(GESTURE, "学委")
    no_crush = peaks_of(GESTURE, "学委", 学委={"liking": {"主角": 0.3}, "romance": {"主角": 0.0}})
    assert with_crush["heart_flutter"] > 0.2 and no_crush["heart_flutter"] == 0


HUMILIATE = [{"type": "humiliate", "actor": "甲", "target": "主角", "public": 0.8, "severity": 0.6}]


def test_caring_bystander_heartache_vs_stranger():
    assert peaks_of(HUMILIATE, "青梅")["xin_teng"] > 0.05
    assert peaks_of(HUMILIATE, "路人")["xin_teng"] == 0


def test_in_world_humiliation_not_amusing():
    """书中人物经历真实后果：当众羞辱不被评成良性违规（safety_frame=0）。"""
    assert peaks_of(HUMILIATE, "青梅")["amusement"] == 0


def test_reborn_hero_watches_the_show():
    assert peaks_of(HUMILIATE, "主角")["kan_xi"] > 0.15


def test_relations_update_after_gesture():
    rep = run_cast(cast([{"id": "s1", "present": ["主角", "学委"], "events": GESTURE}]))
    after = rep["scenes"][0]["characters"]["学委"]
    assert after["liking"]["主角"] > 0.3 and after["romance"]["主角"] > 0.3


def test_expect_missing_hint_and_counter():
    """场景卡写了预期情绪、引擎算不出来 → 提示；算得出来 → 不提示。"""
    miss = run_cast(cast([{"id": "s", "present": ["主角", "路人", "学委"], "events": GESTURE,
                           "expect": [{"who": "路人", "emotions": ["jealousy"]}]}]))
    assert [h["code"] for h in miss["hints"]] == ["EMO_EXPECT_MISSING"]
    ok = run_cast(cast([{"id": "s", "present": ["主角", "青梅", "学委"], "events": GESTURE,
                         "expect": [{"who": "青梅", "emotions": ["jealousy"]}]}]))
    assert ok["hints"] == []


WIN = [{"type": "win", "actor": "主角", "over": "甲", "kind": "status", "public": 0.9}]


def test_win_bystanders_split_by_attitude():
    """旁观当众赢：喜欢赢家的钦佩；讨厌赢家的不钦佩、出羡慕或怨。"""
    fan = peaks_of(WIN, "青梅")
    hater = peaks_of(WIN, "路人", 路人={"liking": {"主角": -0.8, "甲": 0.8}})
    assert fan["admiration"] > 0.15
    assert hater["admiration"] == 0
    assert max(hater["malicious_envy"], hater["benign_envy"], hater["resentment"]) > 0.1


def test_disliking_bystander_does_not_ship():
    """讨厌示好者的旁观者不出「磕到了」。"""
    assert peaks_of(GESTURE, "甲")["ke_dao"] == 0


def test_exposed_loser_shame_and_fear_not_indignation():
    """败露：落败者本是理亏方 → 羞耻、恐惧，不出义愤；普通落败照常觉得被压（有义愤）。"""
    exposed = peaks_of([{**WIN[0], "exposed": True}], "甲")
    plain = peaks_of(WIN, "甲")
    assert exposed["shame"] > 0.4 and exposed["fear"] > 0.3 and exposed["indignation"] == 0
    assert plain["indignation"] > 0.2 and plain["shame"] == 0


def test_rival_she_likes_sadness_over_jealousy():
    """心动对象向自己喜欢的人示好：失落为主、恶意羡慕轻；对被示好者中立：嫉妒更强。"""
    fond = peaks_of(GESTURE, "青梅", 青梅={"liking": {"主角": 0.6, "学委": 0.8}, "romance": {"主角": 0.5}})
    cold = peaks_of(GESTURE, "青梅")
    assert fond["sadness"] > 0.15 and fond["malicious_envy"] < 0.15
    assert cold["jealousy"] > fond["jealousy"] + 0.1


def test_humiliator_not_bored():
    assert peaks_of(HUMILIATE, "甲")["boredom"] == 0


def test_custom_requires_who_and_valid_fields():
    with pytest.raises(ValueError):
        run_cast(cast([{"id": "s", "present": ["主角"], "events": [{"type": "custom", "event": {}}]}]))
    with pytest.raises(ValueError):
        run_cast(cast([{"id": "s", "present": ["主角"],
                        "events": [{"type": "custom", "who": "主角", "event": {"foo": 1}}]}]))
    ok = run_cast(cast([{"id": "s", "present": ["主角", "青梅"], "events": [
        {"type": "custom", "who": "主角", "event": {"category": "A_loss", "goal_impacts": {"bond": -0.8},
                                                   "time_orientation": "past", "reversibility": 0.0}}]}]))
    assert ok["scenes"][0]["characters"]["青梅"]["top"] == []


def test_unknown_event_type_rejected():
    with pytest.raises(ValueError):
        run_cast(cast([{"id": "s", "present": ["主角"], "events": [{"type": "teleport"}]}]))


def test_cli_cast_bad_custom_exit_2(tmp_path):
    src = tmp_path / "bad.json"
    src.write_text(json.dumps(cast([{"id": "s", "present": ["主角"], "events": [
        {"type": "custom", "who": "主角", "event": {"foo": 1}}]}]), ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "emotion_os", "cast", str(src)], capture_output=True,
                       text=True, encoding="utf-8")
    assert r.returncode == 2 and "输入错误" in r.stderr


def test_cli_cast(tmp_path):
    src = tmp_path / "cast.json"
    src.write_text(json.dumps(cast([{"id": "s1", "present": ["主角", "青梅", "学委"], "events": GESTURE}]),
                              ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "emotion_os", "cast", str(src)], capture_output=True,
                       text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["version"] == "emotion-cast-report/1"
