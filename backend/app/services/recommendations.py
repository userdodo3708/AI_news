"""重点推荐（FR-RPT-01 / DEVELOPMENT_PLAN §6.4 阈值表）：推荐级别与理由生成。

纯函数，不依赖数据库与网络，便于单测；由 `GET /api/v1/articles/recommended` 调用。
级别口径与 `app/services/scoring.py` 一致：
- final_score >= 75（THRESHOLD_FEATURED）→ 重点推荐
- 60 ~ 75（THRESHOLD_STANDARD ~ THRESHOLD_FEATURED）→ 值得关注
- 其余 → 一般关注
"""

from __future__ import annotations

from typing import Any

from app.services.scoring import THRESHOLD_FEATURED, THRESHOLD_STANDARD

LEVEL_FEATURED = "重点推荐"
LEVEL_WATCH = "值得关注"
LEVEL_GENERAL = "一般关注"

EVENT_STATUS_LABELS = {
    "confirmed": "所属事件已确认",
    "corroborated": "所属事件已获多源佐证",
    "unverified": "所属事件待证实（仅有 T3/T4 来源）",
}


def recommendation_level(final_score: float | None) -> str:
    if final_score is None:
        return LEVEL_GENERAL
    if final_score >= THRESHOLD_FEATURED:
        return LEVEL_FEATURED
    if final_score >= THRESHOLD_STANDARD:
        return LEVEL_WATCH
    return LEVEL_GENERAL


def build_recommendation(
    *,
    final_score: float | None,
    importance_score: float | None = None,
    novelty_score: float | None = None,
    source_name: str | None = None,
    credibility_tier: int | None = None,
    event_status: str | None = None,
    event_article_count: int | None = None,
) -> dict[str, Any]:
    """生成推荐块：level / is_featured / 可解释理由（全部来自已入库分数字段与来源/事件元数据）。"""
    level = recommendation_level(final_score)
    reasons: list[str] = []
    if final_score is not None:
        if level == LEVEL_FEATURED:
            reasons.append(f"综合评分 {final_score:.2f}，达到重点推荐阈值 {THRESHOLD_FEATURED:g}")
        elif level == LEVEL_WATCH:
            reasons.append(f"综合评分 {final_score:.2f}，处于值得关注区间（{THRESHOLD_STANDARD:g}~{THRESHOLD_FEATURED:g}）")
        else:
            reasons.append(f"综合评分 {final_score:.2f}")
    if importance_score is not None:
        if importance_score >= 81:
            reasons.append(f"重要性 {importance_score:.2f}（行业级重大事件区间 81~100）")
        elif importance_score >= 61:
            reasons.append(f"重要性 {importance_score:.2f}（重要进展区间 61~80）")
        else:
            reasons.append(f"重要性 {importance_score:.2f}")
    if novelty_score is not None and novelty_score >= 61:
        reasons.append(f"新颖度 {novelty_score:.2f}")
    if credibility_tier is not None:
        label = source_name or "来源"
        if credibility_tier == 1:
            reasons.append(f"来源 {label} 为 T1 一手来源")
        elif credibility_tier == 2:
            reasons.append(f"来源 {label} 为 T2 权威媒体")
        else:
            reasons.append(f"来源 {label} 为 T{credibility_tier}，建议交叉验证")
    if event_status:
        reasons.append(EVENT_STATUS_LABELS.get(event_status, f"事件状态 {event_status}"))
    if event_article_count is not None and event_article_count >= 2:
        reasons.append(f"同一事件已有 {event_article_count} 篇报道")
    return {"level": level, "is_featured": level == LEVEL_FEATURED, "reasons": reasons}
