"""v1.0 都市爽点序列库：每条序列的签名类别出场；对照型主张成对断言。"""
from __future__ import annotations

import pytest

from emotion_os.narrative.sequences import SEQUENCES, run_sequence

BY_NAME = {s.name: s for s in SEQUENCES}


@pytest.mark.parametrize("seq", SEQUENCES, ids=lambda s: s.name)
def test_signature(seq):
    out = run_sequence(seq)
    for k, v in out["signature"].items():
        assert v >= 0.2, f"{seq.name} 缺签名类别 {k}（{v}）"
    for k, v in out["absent"].items():
        assert v < 0.2, f"{seq.name} 不应出现 {k}（{v}）"


def test_system_windfall_vs_earned():
    """系统到账（低努力）出自负；靠本事（高努力）出自豪、自负归零（R-APP-13 在都市套路上的体现）。"""
    windfall = run_sequence(BY_NAME["系统到账"])["allPeaks"]
    earned = run_sequence(BY_NAME["靠本事翻身"])
    assert windfall.get("ao_man", 0) > 0.3
    assert earned["absent"]["ao_man"] == 0
    assert earned["signature"]["pride"] > 0.3


def test_hidden_card_lowers_humiliation():
    """扮猪吃虎：同一句当众断言，有底牌时屈辱低于没有底牌（R-APP-18 对比）。"""
    from dataclasses import replace

    base = BY_NAME["扮猪吃虎·重生先知"]
    no_card = replace(base, steps=tuple((lbl, replace(ev, foreknowledge=0.0)) for lbl, ev in base.steps))
    with_card = run_sequence(base)["allPeaks"].get("qu_ru", 0)
    without = run_sequence(no_card)["allPeaks"].get("qu_ru", 0)
    assert 0 < with_card < without * 0.75


def test_names_unique_and_signatures_in_catalog():
    from emotion_os.generation.catalog import CATALOG

    assert len({s.name for s in SEQUENCES}) == len(SEQUENCES)
    for s in SEQUENCES:
        for k in s.signature + s.absent:
            assert k in CATALOG, k
