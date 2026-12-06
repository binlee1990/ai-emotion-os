"""命令行入口（v1.0）：JSON 进、JSON 出，供 novel-studio 等外部工具调用。

    python -m emotion_os curve <输入.json> [--arcs arcs.json] [--minutes-per-chapter 6]
                                [--foreknowledge 0.5] [--from N --to M] [--out 报告.json]
    python -m emotion_os cast <角色与场景.json> [--minutes-between-scenes 30] [--out ...]
    python -m emotion_os sequences [--out ...]
    python -m emotion_os vocabulary

输入格式见 docs/narrative-layer.md。报告写 UTF-8 JSON；不带 --out 时写到标准输出。
退出码：0 成功；2 输入格式错误。提示（hints）不影响退出码——提示只是线索。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .narrative import CurveParams, curve_report, load_beats, vocabulary
from .narrative.cast import run_cast
from .narrative.sequences import run_all


def _read(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _emit(obj: dict, out: str | None) -> None:
    obj = {"engine": f"ai-emotion-os {__version__}", **obj}
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text + "\n", encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m emotion_os", description="ai-emotion-os 叙事层命令行")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("curve", help="读者情绪曲线与提示")
    c.add_argument("input")
    c.add_argument("--arcs")
    c.add_argument("--minutes-per-chapter", type=float, default=6.0)
    c.add_argument("--foreknowledge", type=float, default=0.5)
    c.add_argument("--from", dest="lo", type=int)
    c.add_argument("--to", dest="hi", type=int)
    c.add_argument("--blind", nargs="*", default=[])
    c.add_argument("--out")
    k = sub.add_parser("cast", help="人物情绪与感情线")
    k.add_argument("input")
    k.add_argument("--minutes-between-scenes", type=float, default=30.0)
    k.add_argument("--out")
    s = sub.add_parser("sequences", help="都市爽点序列库真算")
    s.add_argument("--out")
    sub.add_parser("vocabulary", help="功能标签 → 模板事件词库")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "curve":
            doc = _read(a.input)
            arcs = _read(a.arcs) if a.arcs else None
            rng = (a.lo or 1, a.hi or 10**9) if (a.lo or a.hi) else None
            beats = load_beats(doc, arcs, foreknowledge=a.foreknowledge, chapter_range=rng)
            if not beats:
                raise ValueError("输入里没有可计算的拍（章节范围为空或记录为空）")
            params = CurveParams(minutes_per_chapter=a.minutes_per_chapter, blind=tuple(a.blind))
            _emit(curve_report(beats, params), a.out)
        elif a.cmd == "cast":
            _emit(run_cast(_read(a.input), minutes_between_scenes=a.minutes_between_scenes), a.out)
        elif a.cmd == "sequences":
            _emit(run_all(), a.out)
        else:
            _emit({"version": "emotion-vocabulary/1", **vocabulary()}, None)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"输入错误：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
