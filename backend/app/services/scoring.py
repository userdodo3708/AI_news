"""重要性 / 新颖度 / 可信度评分与阈值（DEVELOPMENT_PLAN §6.4，scoring_v1）。"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

SCORING_VERSION = "scoring_v1"


@dataclass(frozen=True)
class ScoringWeights:
    importance: float = 0.45
    novelty: float = 0.30
    credibility: float = 0.25


WEIGHTS = ScoringWeights()

# 来源等级基准分（T1~T4）
TIER_BASE_CREDIBILITY: dict[int, float] = {1: 95.0, 2: 75.0, 3: 55.0, 4: 45.0}
# 仅有 T3/T4 来源且无一手佐证时的可信度上限
UNVERIFIED_TIER_CAP = 60.0
CORROBORATION_BONUS = 5.0

# 阈值（DEVELOPMENT_PLAN §6.4）
THRESHOLD_REJECT = 40.0  # < 40：仅存元数据，rejected，不深度分析
THRESHOLD_STANDARD = 60.0  # 60~74：完整分析 + 实体/主题 + 日报候选
THRESHOLD_FEATURED = 75.0  # >= 75：重点推荐 + 知识沉淀 + 订阅推送候选
DEFAULT_SUBSCRIPTION_MIN_SCORE = 60.0


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def credibility_score(tier: int, *, independent_t1_t2_sources: int = 0) -> float:
    """按来源等级计算可信度（DEVELOPMENT_PLAN §6.4）。

    - T1 基准 95、T2 基准 75、T3 基准 55、T4 基准 45
    - 同一事件有 >=2 个独立 T1/T2 来源时 +5
    - 仅有 T3/T4 来源且无一手佐证（independent_t1_t2_sources == 0）时上限 60
    """
    if tier not in TIER_BASE_CREDIBILITY:
        raise ValueError(f"credibility tier must be 1..4, got {tier}")
    score = TIER_BASE_CREDIBILITY[tier]
    if independent_t1_t2_sources >= 2:
        score += CORROBORATION_BONUS
    if tier in (3, 4) and independent_t1_t2_sources == 0:
        score = min(score, UNVERIFIED_TIER_CAP)
    return _clamp(score)


def final_score(
    importance: float,
    novelty: float,
    credibility: float,
    weights: ScoringWeights = WEIGHTS,
) -> float:
    """综合分 = 0.45·重要性 + 0.30·新颖度 + 0.25·可信度，保留两位小数。"""
    for name, value in (("importance", importance), ("novelty", novelty), ("credibility", credibility)):
        if not 0.0 <= value <= 100.0:
            raise ValueError(f"{name} must be within 0..100, got {value}")
    total = weights.importance * importance + weights.novelty * novelty + weights.credibility * credibility
    return float(Decimal(str(total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class ScoreDecision:
    action: Literal["reject", "metadata_only", "standard", "featured"]  # type: ignore[name-defined]
    deep_analysis: bool
    entity_topic_extraction: bool
    knowledge_ingest: bool
    report_candidate: bool
    push_eligible: bool


def decide(score: float, *, subscription_min_score: float = DEFAULT_SUBSCRIPTION_MIN_SCORE) -> ScoreDecision:
    """根据综合分决定后续处理级别（DEVELOPMENT_PLAN §6.4 阈值表）。"""
    if score < THRESHOLD_REJECT:
        return ScoreDecision("reject", False, False, False, False, False)
    if score < THRESHOLD_STANDARD:
        # 40~59：入库展示，不做实体关系与知识沉淀
        return ScoreDecision("metadata_only", True, False, False, False, False)
    if score < THRESHOLD_FEATURED:
        return ScoreDecision(
            "standard",
            deep_analysis=True,
            entity_topic_extraction=True,
            knowledge_ingest=True,
            report_candidate=True,
            push_eligible=score >= subscription_min_score,
        )
    return ScoreDecision(
        "featured",
        deep_analysis=True,
        entity_topic_extraction=True,
        knowledge_ingest=True,
        report_candidate=True,
        push_eligible=score >= subscription_min_score,
    )
