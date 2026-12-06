"""叙事层（v1.0）：规划层的拍 → 读者情绪曲线；角色档案 → 人物情绪与感情线；都市爽点序列库。

设计与假设见 docs/narrative-layer.md。叙事层只组合引擎核心（评价→生成→动力学），
不改核心映射；读者认同、叙事时间折算、习惯化自发恢复等叙事假设都留在本层。
"""
from .reader import CurveParams, curve_report, diagnose, run_curve, urban_reader
from .records import load_beats
from .templates import ANTAGONIST, PARTNER, Beat, beat_events, vocabulary

__all__ = [
    "ANTAGONIST", "PARTNER", "Beat", "CurveParams", "beat_events", "curve_report",
    "diagnose", "load_beats", "run_curve", "urban_reader", "vocabulary",
]
