"""v1 路由汇总。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import articles, auth, entities, knowledge, reports, reviews, runs, search, sources, subscriptions, trends
from app.core.config import get_settings
from app.services.heat import DEFAULT_HEAT_FORMULA
from app.services.pricing import pricing_table
from app.services.scoring import (
    DEFAULT_SUBSCRIPTION_MIN_SCORE,
    SCORING_VERSION,
    THRESHOLD_FEATURED,
    THRESHOLD_REJECT,
    THRESHOLD_STANDARD,
    WEIGHTS,
)

router = APIRouter()
router.include_router(auth.router)
router.include_router(auth.me_router)
router.include_router(runs.router)
router.include_router(articles.router)
router.include_router(sources.router)
router.include_router(reports.router)
router.include_router(reviews.router)
router.include_router(search.router)
router.include_router(knowledge.router)
router.include_router(entities.router)
router.include_router(trends.router)
router.include_router(subscriptions.router)


@router.get("/meta/scoring", tags=["meta"])
def scoring_meta() -> dict:
    return {
        "version": SCORING_VERSION,
        "weights": {
            "importance": WEIGHTS.importance,
            "novelty": WEIGHTS.novelty,
            "credibility": WEIGHTS.credibility,
        },
        "thresholds": {
            "reject": THRESHOLD_REJECT,
            "standard": THRESHOLD_STANDARD,
            "featured": THRESHOLD_FEATURED,
            "default_subscription_min_score": DEFAULT_SUBSCRIPTION_MIN_SCORE,
        },
    }


@router.get("/meta/heat", tags=["meta"])
def heat_meta() -> dict:
    f = DEFAULT_HEAT_FORMULA
    return {"version": f.version, "a": f.a, "b": f.b, "c": f.c, "d": f.d}


@router.get("/meta/pricing", tags=["meta"])
def pricing_meta() -> dict:
    """模型单价表与版本（TD-09）：用于核对 cost_usd 口径。"""
    return pricing_table(get_settings())
