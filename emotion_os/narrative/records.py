"""规划记录 → Beat 的读入口（v1.0）。

支持两种输入：
- ``emotion-beats/1``：通用拍序列（novel-studio 桥接脚本把章纲草稿转成这一格式）；
- ``reference-chapters/1``：novel-studio 参考库的逐章拆书记录（chapters.json），
  只读功能标签、兑现、钩子、major，不读梗概文字。感情推进（x.romance）与系统露角
  （x.system）只在拆书原始批次里有；参考库规范化时不保留 x，读参考库时这两项恒为假。
单元分组可选读 ``reference-arcs/1``（arcs.json）的章节范围；高潮章、转折章不读——
它们在验证脚本里是留出标签。
"""
from __future__ import annotations

from .templates import ANTAGONIST, PARTNER, Beat


def _beat_from_beats_item(d: dict, default_fk: float) -> Beat:
    return Beat(
        id=str(d["id"]),
        primary=d.get("primary") or "other",
        secondary=tuple(d.get("secondary") or ()),
        payoff=d.get("payoff"),
        hook=d.get("hook"),
        major=d.get("major"),
        chapter=d.get("chapter"),
        unit=d.get("unit"),
        romance=bool(d.get("romance", False)),
        system_decisive=bool(d.get("systemDecisive", False)),
        foreknowledge=float(default_fk if d.get("foreknowledge") is None else d["foreknowledge"]),
        public=d.get("public"),
        antagonist=d.get("antagonist") or ANTAGONIST,
        partner=d.get("partner") or PARTNER,
        label=d.get("label", ""),
    )


def _beat_from_reference(rec: dict, unit: str | None, default_fk: float) -> Beat:
    payoff = rec.get("payoff")
    hook = rec.get("hook") or {}
    major = rec.get("major") or {}
    x = rec.get("x") or {}
    romance = any(r.get("stateChange") for r in (x.get("romance") or []))
    system = x.get("system") or {}
    return Beat(
        id=f"ch{rec['n']}",
        chapter=rec["n"],
        primary=rec.get("primary") or "other",
        secondary=tuple(rec.get("secondary") or ()),
        payoff=payoff.get("type") if isinstance(payoff, dict) else None,
        hook=hook.get("type") if isinstance(hook, dict) else None,
        major=major.get("type") if isinstance(major, dict) else None,
        unit=unit,
        romance=romance,
        system_decisive=bool(system.get("decisive", False)),
        foreknowledge=default_fk,
    )


def _arc_index(arcs: dict | None) -> dict[int, str]:
    idx: dict[int, str] = {}
    if not arcs:
        return idx
    for a in arcs.get("arcs", []):
        lo, hi = a["chapters"]
        for n in range(lo, hi + 1):
            idx[n] = a["id"]
    return idx


def _reference_chapters(doc: dict) -> list[dict]:
    if "records" in doc:            # 参考库 chapters.json：records 可能是列表或按章号的映射
        recs = doc["records"]
        recs = list(recs.values()) if isinstance(recs, dict) else recs
    else:
        recs = doc.get("chapters", [])
    return sorted(recs, key=lambda r: r["n"])


def load_beats(doc: dict, arcs: dict | None = None, foreknowledge: float = 0.5,
               chapter_range: tuple[int, int] | None = None) -> list[Beat]:
    version = str(doc.get("version", ""))
    if version.startswith("emotion-beats/"):
        doc_fk = foreknowledge if doc.get("foreknowledge") is None else doc["foreknowledge"]
        beats = [_beat_from_beats_item(d, doc_fk) for d in doc["beats"]]
    elif version.startswith("reference-chapters/") or "records" in doc or "chapters" in doc:
        idx = _arc_index(arcs)
        beats = [_beat_from_reference(r, idx.get(r["n"]), foreknowledge) for r in _reference_chapters(doc)]
    else:
        raise ValueError(f"不认识的输入格式：version={version!r}（支持 emotion-beats/1、reference-chapters/1）")
    if chapter_range:
        lo, hi = chapter_range
        beats = [b for b in beats if b.chapter is None or lo <= b.chapter <= hi]
    return beats
