"""读者情绪曲线：一串规划层的拍 → 读者视角逐拍情绪 + 单元峰终 + 提示（v1.0）。

模型假设（逐条写在 docs/narrative-layer.md「假设」一节，均为自设待标定）：
- 读者认同主角：主角的得失按读者自身目标评价；对手、感情对象的好恶写在读者画像里。
- 叙事时间：每章折算 minutes_per_chapter 分钟引擎时间（默认 6），章内事件间隔 1 分钟。
  引擎的半衰期是分钟尺度，这个折算决定「憋屈能撑几章还能转成爽」。
- 习惯化自发恢复：同类刺激的重复计数按 habituation_recovery_chapters 章半衰恢复
  （Thompson & Spencer 1966 习惯化判据之一「自发恢复」）。只在叙事层改写计数，不改核心代码；
  但计数随之成为小数，恢复到 1 以下后，引擎把下一次同类刺激当新激发叠加、不再按重复替换——
  这是「恢复」的应有之义，也意味着叙事层改变了核心在长间隔上的合并结果。
- 提示只是线索：与 novel-studio 的 outline-check 一样，提示不等于问题，读稿定性。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..core.agent import AgentProfile
from ..core.types import Goal, Personality
from ..engine import EmotionEngine
from ..generation.catalog import CATALOG
from .templates import ANTAGONIST, PARTNER, Beat, beat_events

# 兑现感（读者「得到了」）：峰值取本拍内这些类别的最大发作强度
REWARD = (
    "shuang", "jie_qi", "fiero", "ecstasy", "schadenfreude", "gloating", "joy", "excitement",
    "pride", "accomplishment", "heart_flutter", "kama_muta", "relief", "superiority",
    "ao_man", "romantic_passion",
)
# 意外（读者「没想到」）：揭示与反转的认识性回报，单列——功能词表里兑现指主角实际得到，
# 顿悟不算兑现（v1.0 开发书上把 aha 算进兑现会让揭示章挤占单元峰值）
SURPRISE = ("aha", "surprise", "shock")
# 压力（读者「憋着」）：拍末残余
TENSION = ("bie_qu", "wei_yuan", "qu_ru", "indignation", "anxiety", "suspense", "fear", "frustration")
# 牵引（读者「想往下看」）：拍末残余
PULL = ("anticipation", "hope", "curiosity", "suspense", "kan_xi", "interest", "bu_gan_xin")


def urban_reader(antagonist: str = ANTAGONIST, partner: str = PARTNER) -> AgentProfile:
    """起点男频都市读者画像（自设）：地位与公平最重，其次财富、感情、能力与好奇。"""
    return AgentProfile(
        agent_id="urban-reader",
        goals={
            "esteem": Goal("esteem", "主角被看见、被认可", 0.85),
            "justice": Goal("justice", "看轻主角的人付出代价", 0.75),
            "wealth": Goal("wealth", "钱与资产", 0.7),
            "bond": Goal("bond", "感情回报", 0.65),
            "craft": Goal("craft", "能力与资源成长", 0.55),
            "curiosity": Goal("curiosity", "想知道接下来与真相", 0.6),
        },
        personality=Personality(neuroticism=0.45, openness=0.6, extraversion=0.5),
        regulation_capacity=0.5,
        empathic_trait=0.7,
        sensation_seeking=0.6,
        liking={antagonist: -0.7, partner: 0.6},
    )


@dataclass
class CurveParams:
    minutes_per_chapter: float = 6.0
    habituation_recovery_chapters: float = 8.0
    flat_len: int = 5                # 连续几拍算平路
    flat_level: float = 0.3
    suppression_len: int = 4         # 连续几拍憋着没兑现
    suppression_level: float = 0.35
    payoff_level: float = 0.5
    fatigue_multiplier: float = 0.5  # 同类兑现被习惯化压到这个乘数以下
    blind: tuple[str, ...] = ()


@dataclass
class BeatResult:
    beat: Beat
    reward: float
    surprise: float
    charge_before: float
    tension: float
    pull: float
    boredom: float
    habituation: float
    charge: float
    templates: list[str]
    top: list[dict]
    reward_peak_category: str | None

    def as_dict(self) -> dict:
        b = self.beat
        return {
            "id": b.id, "chapter": b.chapter, "unit": b.unit, "primary": b.primary,
            "payoff": b.payoff, "hook": b.hook,
            "reward": round(self.reward, 3), "surprise": round(self.surprise, 3), "tension": round(self.tension, 3),
            "pull": round(self.pull, 3), "boredom": round(self.boredom, 3),
            "habituation": round(self.habituation, 3), "charge": round(self.charge, 3),
            "chargeBefore": round(self.charge_before, 3),
            "rewardPeak": self.reward_peak_category,
            "templates": self.templates, "top": self.top,
        }


def _max_act(state, cats) -> float:
    return max((state.activation(c) for c in cats), default=0.0)


def run_curve(beats: list[Beat], params: CurveParams | None = None,
              reader: AgentProfile | None = None) -> list[BeatResult]:
    p = params or CurveParams()
    eng = EmotionEngine(reader or urban_reader())
    blind = frozenset(p.blind)
    out: list[BeatResult] = []
    recover = math.pow(0.5, 1.0 / max(p.habituation_recovery_chapters, 1e-6))
    for i, b in enumerate(beats):
        if i > 0:
            eng.dynamics.tick(eng.state, p.minutes_per_chapter)
            eng.state.habituation = {k: v * recover for k, v in eng.state.habituation.items() if v * recover > 0.05}
        reward, peak_cat, hab_payoff, surprise = 0.0, None, 1.0, 0.0
        charge_before = eng.state.charges.get(b.antagonist, 0.0)
        names: list[str] = []
        j = 0
        for te in beat_events(b, blind):
            if te.requires_charge and eng.state.charges.get(b.antagonist, 0.0) < 0.1:
                continue
            res = eng.process(te.event, dt_minutes=1.0 if j else 0.0)
            j += 1
            names.append(te.name)
            if b.payoff and te.event.stimulus_key == f"payoff:{b.payoff}":
                hab_payoff = min(hab_payoff, res.habituation_multiplier)
            for ep in res.episodes:
                if ep.category in SURPRISE:
                    surprise = max(surprise, ep.intensity)
                if ep.category in REWARD and ep.intensity > reward:
                    reward, peak_cat = ep.intensity, ep.category
        st = eng.state
        expr = eng.expressor.describe(st, top_k=3, min_activation=0.05)
        out.append(BeatResult(
            beat=b, reward=reward, surprise=surprise, charge_before=charge_before,
            tension=_max_act(st, TENSION),
            pull=min(1.0, _max_act(st, PULL) + 0.15 * min(1.0, st.wanting_pool)),
            boredom=st.activation("boredom"),
            habituation=hab_payoff,
            charge=st.charges.get(b.antagonist, 0.0),
            templates=names,
            top=[{"category": e.category, "zh": e.zh, "word": e.word, "intensity": e.intensity}
                 for e in expr.entries],
            reward_peak_category=peak_cat,
        ))
    return out


# ---------------- 提示 ----------------

@dataclass
class Hint:
    code: str
    beats: list[str]
    message: str
    unit: str | None = None

    def as_dict(self) -> dict:
        d = {"code": self.code, "beats": self.beats, "message": self.message}
        if self.unit:
            d["unit"] = self.unit
        return d


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    runs, start = [], None
    for i, f in enumerate(flags + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            runs.append((start, i - 1))
            start = None
    return runs


def diagnose(results: list[BeatResult], p: CurveParams | None = None) -> list[Hint]:
    p = p or CurveParams()
    hints: list[Hint] = []
    ids = [r.beat.id for r in results]
    # 平路：连续若干拍既没兑现、也没压力、也没牵引
    flat = [max(r.reward, r.surprise) < p.flat_level and r.tension < p.flat_level and r.pull < p.flat_level
            for r in results]
    for s, e in _runs(flat):
        if e - s + 1 >= p.flat_len:
            hints.append(Hint("EMO_FLAT", ids[s:e + 1],
                              f"连续 {e - s + 1} 拍读者既没得到、也没憋着、也没在等：读稿确认是否有小型揭晓或关系推进没标出来。"))
    # 憋屈过长：压力在、兑现迟迟不来
    held = [r.tension >= p.suppression_level and r.reward < p.payoff_level for r in results]
    for s, e in _runs(held):
        if e - s + 1 >= p.suppression_len:
            hints.append(Hint("EMO_SUPPRESSION_LONG", ids[s:e + 1],
                              f"压力持续 {e - s + 1} 拍没有兑现：憋屈在引擎里会衰减，兑现来得越晚爽感越打折。"))
    for r in results:
        b = r.beat
        # 同类兑现疲劳
        if b.payoff and r.habituation < p.fatigue_multiplier:
            hints.append(Hint("EMO_PAYOFF_FATIGUE", [b.id],
                              f"「{b.payoff}」类兑现近期反复出现，习惯化乘数 {r.habituation:.2f}：换兑现类型或拉开间隔。"))
        # 对决没铺垫：对决兑现或高潮章，进入本拍时读者对对手没有怒账（本拍自带的施压不算铺垫；
        # 「地位」兑现含单纯被认可，不查）
        if (b.payoff == "victory" or b.primary == "climax") and r.charge_before < 0.1:
            hints.append(Hint("EMO_PAYOFF_UNPRIMED", [b.id],
                              "进入这一拍时读者对对手没有积着的不平：对手若在本拍才出现，打脸前缺铺垫，解气打折。"))
    return hints


def unit_summary(results: list[BeatResult], p: CurveParams | None = None) -> tuple[list[dict], list[Hint]]:
    """按单元汇总：峰值位置、终值、峰终记忆；虎头蛇尾与怒账未清给提示。"""
    p = p or CurveParams()
    order: list[str] = []
    groups: dict[str, list[BeatResult]] = {}
    for r in results:
        u = r.beat.unit or "_"
        if u not in groups:
            order.append(u)
            groups[u] = []
        groups[u].append(r)
    units, hints = [], []
    for u in order:
        rs = groups[u]
        peak_i = max(range(len(rs)), key=lambda i: rs[i].reward)
        peak = rs[peak_i].reward
        end = max(r.reward for r in rs[-2:])
        units.append({
            "unit": None if u == "_" else u,
            "beats": [r.beat.id for r in rs],
            "peakBeat": rs[peak_i].beat.id, "peak": round(peak, 3),
            "end": round(end, 3), "remembered": round(0.5 * peak + 0.5 * end, 3),
            "openCharge": round(rs[-1].charge, 3),
        })
        if len(rs) >= 4 and peak >= p.payoff_level and end < 0.5 * peak and peak_i < len(rs) * 2 / 3:
            hints.append(Hint("EMO_WEAK_END", [rs[peak_i].beat.id, rs[-1].beat.id],
                              f"单元峰值在前段（{peak:.2f}），收尾只有 {end:.2f}：峰终记忆偏低，读者记住的是平淡的结尾。",
                              unit=None if u == "_" else u))
        # 单元末未清怒账只记在 units[].openCharge，不作提示：开发书 gaokao 72 段里
        # 37 段触发（成功作品常把对手跨单元带着走），没有区分力（docs/validation/README.md）
    return units, hints


def curve_report(beats: list[Beat], params: CurveParams | None = None,
                 reader: AgentProfile | None = None) -> dict:
    p = params or CurveParams()
    res = run_curve(beats, p, reader)
    units, unit_hints = unit_summary(res, p)
    hints = diagnose(res, p) + unit_hints
    counts: dict[str, int] = {}
    for h in hints:
        counts[h.code] = counts.get(h.code, 0) + 1
    return {
        "version": "emotion-curve/1",
        "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in p.__dict__.items()},
        "beats": [r.as_dict() for r in res],
        "units": units,
        "hints": [h.as_dict() for h in hints],
        "hintCounts": counts,
        "categories": {c: CATALOG[c].zh for c in REWARD + SURPRISE + TENSION + PULL},
    }
