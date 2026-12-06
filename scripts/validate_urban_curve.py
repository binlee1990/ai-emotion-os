"""读者情绪曲线在两本已拆都市书上的验证（v1.0）。

数据：novel-studio 参考库 .runtime/references/<work>/chapters.json（逐章拆书记录，输入）
与 arcs.json（剧情段，章节范围作分组；climax.chapter 是留出标签，不进输入）。
本仓不带数据：用 --refs 指向参考库根目录。

检验：
  M1 段内高潮定位：每段按引擎「兑现感」给各章排名，看标注高潮章的分位（1=段内最高）。
     对照：B0 随机（分位期望 0.5）、B1 朴素标签分（有兑现 +1，主功能是 win 或 climax +1）、
     B2 位置（越靠后越高）、B3 位置+朴素标签。引擎用盲化版：主功能与辅功能里的 climax
     都按「冲突+兑现」处理，即和朴素标签同口径地把 climax 当成一次对决兑现。剩下的信息量
     ——「这一章是对决兑现」——两者都用了，比较是公平的；但这仍是标签信息，不是引擎自己发现的。
  M2 打乱对照：段内章序随机打乱 N 次（不在剧情段里的章不动），比较真实章序与打乱后的
     峰终记忆和提示率；同样的打乱也算一遍朴素标签分的峰终，作为基线——引擎的峰终区分力
     若不超过朴素标签，就只说明作者把兑现放在段后部，不说明引擎有增量。
  消融：另算每章 1e5 分钟（章与章之间情绪全部衰减完）的 M1，输出在 m1_blind_noDynamics。
用法：
  python scripts/validate_urban_curve.py --refs <参考库根> --work gaokao --grid      # 开发书调参
  python scripts/validate_urban_curve.py --refs <参考库根> --work meili --minutes 6 --fk 0.5 --out <json>
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import statistics
import sys
from pathlib import Path

try:
    from emotion_os.narrative import CurveParams, curve_report, load_beats
except ImportError:  # 仓库内裸跑
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from emotion_os.narrative import CurveParams, curve_report, load_beats

ADV = {"win", "climax"}


def load(refs: Path, work: str):
    doc = json.loads((refs / work / "chapters.json").read_text(encoding="utf-8"))
    arcs = json.loads((refs / work / "arcs.json").read_text(encoding="utf-8"))
    return doc, arcs


def avg_rank_percentile(scores: list[float], idx: int) -> float:
    """标注章在段内的分位：1=最高，0=最低，并列取平均名次。"""
    n = len(scores)
    if n == 1:
        return 1.0
    below = sum(1 for s in scores if s < scores[idx])
    ties = sum(1 for s in scores if s == scores[idx]) - 1
    return (below + 0.5 * ties) / (n - 1)


def top_k_hit(scores: list[float], idx: int, k: int) -> float:
    """标注章进前 k 的概率（并列按随机打破计期望）。"""
    s = scores[idx]
    higher = sum(1 for x in scores if x > s)
    equal = sum(1 for x in scores if x == s)
    if higher >= k:
        return 0.0
    slots = k - higher
    return min(1.0, slots / equal)


def arc_slices(beats_out: list[dict], arcs: dict, min_len: int = 4):
    by_ch = {b["chapter"]: b for b in beats_out}
    for a in arcs["arcs"]:
        lo, hi = a["chapters"]
        cl = (a.get("climax") or {}).get("chapter")
        chs = [n for n in range(lo, hi + 1) if n in by_ch]
        if cl is None or cl not in chs or len(chs) < min_len:
            continue
        yield a, chs, chs.index(cl), [by_ch[n] for n in chs]


def naive(b: dict) -> float:
    return (1.0 if b["payoff"] else 0.0) + (1.0 if b["primary"] in ADV else 0.0)


def m1(report: dict, arcs: dict) -> dict:
    rows = []
    for a, chs, ci, bs in arc_slices(report["beats"], arcs):
        n = len(chs)
        eng = [b["reward"] for b in bs]
        b1 = [naive(b) for b in bs]
        b2 = [i / (n - 1) for i in range(n)]
        b3 = [naive(b) + 1.5 * i / (n - 1) for i, b in enumerate(bs)]
        b4 = [b["reward"] + 0.5 * i / (n - 1) for i, b in enumerate(bs)]   # 引擎+位置
        rows.append({
            "arc": a["id"], "n": n, "climaxIndex": ci,
            "engine": avg_rank_percentile(eng, ci), "naive": avg_rank_percentile(b1, ci),
            "position": avg_rank_percentile(b2, ci), "positionNaive": avg_rank_percentile(b3, ci),
            "enginePosition": avg_rank_percentile(b4, ci),
            "engineTop2": top_k_hit(eng, ci, 2), "naiveTop2": top_k_hit(b1, ci, 2),
            "positionTop2": top_k_hit(b2, ci, 2), "positionNaiveTop2": top_k_hit(b3, ci, 2),
            "enginePositionTop2": top_k_hit(b4, ci, 2), "chanceTop2": min(1.0, 2 / n),
        })
    keys = ["engine", "naive", "position", "positionNaive", "enginePosition",
            "engineTop2", "naiveTop2", "positionTop2", "positionNaiveTop2", "enginePositionTop2", "chanceTop2"]
    summary = {k: round(statistics.mean(r[k] for r in rows), 3) for k in keys}
    # 配对比较：引擎相对各基线的胜/平/负段数
    for base in ("naive", "position", "positionNaive"):
        w = sum(1 for r in rows if r["engine"] > r[base] + 1e-9)
        l = sum(1 for r in rows if r["engine"] < r[base] - 1e-9)
        summary[f"engineVs_{base}"] = {"win": w, "loss": l, "tie": len(rows) - w - l}
    w = sum(1 for r in rows if r["enginePosition"] > r["positionNaive"] + 1e-9)
    l = sum(1 for r in rows if r["enginePosition"] < r["positionNaive"] - 1e-9)
    summary["enginePositionVs_positionNaive"] = {"win": w, "loss": l, "tie": len(rows) - w - l}
    summary["arcs"] = len(rows)
    return {"summary": summary, "rows": rows}


def _peak_end(scores: list[float], payoff_level: float) -> tuple[float, float, bool]:
    """与 reader.unit_summary 同一公式：峰终记忆、末值（末两拍最大）、是否虎头蛇尾。"""
    peak_i = max(range(len(scores)), key=lambda i: scores[i])
    peak, end = scores[peak_i], max(scores[-2:])
    weak = len(scores) >= 4 and peak >= payoff_level and end < 0.5 * peak and peak_i < len(scores) * 2 / 3
    return 0.5 * peak + 0.5 * end, end, weak


def naive_beat(b) -> float:
    return 0.5 * (1.0 if b.payoff else 0.0) + 0.5 * (1.0 if b.primary in ADV else 0.0)


def m2(doc: dict, arcs: dict, params: CurveParams, fk: float, shuffles: int, seed: int) -> dict:
    beats = load_beats(doc, arcs, foreknowledge=fk)
    real = curve_report(beats, params)
    rng = random.Random(seed)

    def stats(rep: dict, seq: list) -> dict:
        units = [u for u in rep["units"] if u["unit"] is not None and len(u["beats"]) >= 4]
        names = {u["unit"] for u in units}
        nunits = max(1, len(units))
        c = rep["hintCounts"]
        weak = sum(1 for h in rep["hints"] if h["code"] == "EMO_WEAK_END" and h.get("unit") in names)
        # 朴素标签基线：同一章序，用标签分算同一套峰终
        by_unit: dict[str, list[float]] = {}
        for b in seq:
            if b.unit in names:
                by_unit.setdefault(b.unit, []).append(naive_beat(b))
        nv = [_peak_end(v, params.payoff_level) for v in by_unit.values()]
        return {
            "remembered": statistics.mean(u["remembered"] for u in units),
            "end": statistics.mean(u["end"] for u in units),
            "weakEndRate": weak / nunits,
            "suppressionPer100": 100 * c.get("EMO_SUPPRESSION_LONG", 0) / len(rep["beats"]),
            "flatPer100": 100 * c.get("EMO_FLAT", 0) / len(rep["beats"]),
            "fatiguePer100": 100 * c.get("EMO_PAYOFF_FATIGUE", 0) / len(rep["beats"]),
            "naiveRemembered": statistics.mean(x[0] for x in nv),
            "naiveEnd": statistics.mean(x[1] for x in nv),
            "naiveWeakEndRate": sum(1 for x in nv if x[2]) / nunits,
        }

    real_s = stats(real, beats)
    groups: dict[str, list] = {}
    order: list[str] = []
    for b in beats:
        u = b.unit or f"_{b.id}"          # 不在剧情段里的章各自成组，不参与打乱
        if u not in groups:
            groups[u] = []
            order.append(u)
        groups[u].append(b)
    sh = []
    for _ in range(shuffles):
        seq = []
        for u in order:
            g = groups[u][:]
            rng.shuffle(g)
            seq += g
        sh.append(stats(curve_report(seq, params), seq))
    out = {"real": {k: round(v, 3) for k, v in real_s.items()}, "shuffled": {}}
    for k in real_s:
        vals = [s[k] for s in sh]
        mean = statistics.mean(vals)
        # 打乱分布中不比真实章序「更好」的比例（单侧经验 p）：remembered/end 越高越好，其余越低越好
        if k in ("remembered", "end", "naiveRemembered", "naiveEnd"):
            p = sum(1 for v in vals if v >= real_s[k]) / len(vals)
        else:
            p = sum(1 for v in vals if v <= real_s[k]) / len(vals)
        out["shuffled"][k] = {"mean": round(mean, 3), "min": round(min(vals), 3),
                              "max": round(max(vals), 3), "p": round(p, 3)}
    return out


def run(refs: Path, work: str, minutes: float, fk: float, shuffles: int, seed: int) -> dict:
    doc, arcs = load(refs, work)
    params = CurveParams(minutes_per_chapter=minutes, blind=("climax",))
    rep = curve_report(load_beats(doc, arcs, foreknowledge=fk), params)
    open_rep = curve_report(load_beats(doc, arcs, foreknowledge=fk), CurveParams(minutes_per_chapter=minutes))
    no_dyn = curve_report(load_beats(doc, arcs, foreknowledge=fk),
                          CurveParams(minutes_per_chapter=1e5, blind=("climax",)))
    return {
        "work": work, "minutesPerChapter": minutes, "foreknowledge": fk,
        "chapters": len(rep["beats"]),
        "m1_blind": m1(rep, arcs)["summary"],
        "m1_unblind": m1(open_rep, arcs)["summary"],
        "m1_blind_noDynamics": {k: v for k, v in m1(no_dyn, arcs)["summary"].items()
                                if k in ("engine", "engineTop2", "arcs")},
        "m2": m2(doc, arcs, CurveParams(minutes_per_chapter=minutes), fk, shuffles, seed),
        "hintCountsReal": open_rep["hintCounts"],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refs", required=True, type=Path)
    ap.add_argument("--work", required=True)
    ap.add_argument("--grid", action="store_true", help="开发书网格：minutes×foreknowledge，只看 M1 盲化")
    ap.add_argument("--minutes", type=float, default=6.0)
    ap.add_argument("--fk", type=float, default=0.5)
    ap.add_argument("--shuffles", type=int, default=30)
    ap.add_argument("--seed", type=int, default=20261206)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.grid:
        doc, arcs = load(a.refs, a.work)
        rows = []
        for minutes, fk in itertools.product((3.0, 6.0, 10.0, 15.0), (0.3, 0.5, 0.7)):
            rep = curve_report(load_beats(doc, arcs, foreknowledge=fk),
                               CurveParams(minutes_per_chapter=minutes, blind=("climax",)))
            s = m1(rep, arcs)["summary"]
            rows.append({"minutes": minutes, "fk": fk, "engine": s["engine"],
                         "engineTop2": s["engineTop2"], "enginePosition": s["enginePosition"],
                         "positionNaive": s["positionNaive"], "arcs": s["arcs"]})
        result = {"work": a.work, "grid": rows}
    else:
        result = run(a.refs, a.work, a.minutes, a.fk, a.shuffles, a.seed)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
