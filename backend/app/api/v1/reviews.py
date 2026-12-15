"""人工审核接口（DEVELOPMENT_PLAN §7.6）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Article, Report, Review
from app.db.session import get_db

router = APIRouter(prefix="/reviews", tags=["reviews"])


class HumanReviewCreate(BaseModel):
    target_type: Literal["article", "report", "knowledge_item", "trend_signal"]
    target_id: int
    verdict: Literal["pass", "fail", "needs_revision"]
    details: dict[str, Any] = Field(default_factory=dict)
    check_type: Literal["fact_check", "citation_check", "dedup_check", "human_review"] = "human_review"


def review_to_dict(review: Review) -> dict[str, Any]:
    return {
        "id": review.id,
        "target_type": review.target_type,
        "target_id": review.target_id,
        "check_type": review.check_type,
        "verdict": review.verdict,
        "details": review.details,
        "reviewer_type": review.reviewer_type,
        "reviewer_id": review.reviewer_id,
        "agent_run_id": review.agent_run_id,
        "created_at": review.created_at.isoformat() if isinstance(review.created_at, datetime) else None,
    }


@router.get("")
def list_reviews(
    target_type: str | None = None,
    verdict: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Review).order_by(Review.id.desc()).offset(offset).limit(max(1, min(limit, 200)))
    if target_type:
        stmt = stmt.where(Review.target_type == target_type)
    if verdict:
        stmt = stmt.where(Review.verdict == verdict)
    return {"items": [review_to_dict(r) for r in db.scalars(stmt).all()], "limit": limit, "offset": offset}


@router.get("/pending")
def pending_reviews(limit: int = 20, db: Session = Depends(get_db)) -> dict[str, Any]:
    reports = db.scalars(
        select(Report).where(Report.status == "reviewing").order_by(Report.id.desc()).limit(max(1, min(limit, 100)))
    ).all()
    articles = db.scalars(
        select(Article)
        .where(Article.status == "analyzed", Article.duplicate_of.is_(None), Article.final_score >= 60)
        .order_by(Article.final_score.desc(), Article.id.desc())
        .limit(max(1, min(limit, 100)))
    ).all()
    return {
        "reports": [
            {
                "id": r.id,
                "title": r.title,
                "report_type": r.report_type,
                "period_start": r.period_start.isoformat() if r.period_start else None,
                "period_end": r.period_end.isoformat() if r.period_end else None,
                "status": r.status,
            }
            for r in reports
        ],
        "articles": [
            {
                "id": a.id,
                "title": a.title,
                "category": a.category,
                "final_score": float(a.final_score) if a.final_score is not None else None,
                "status": a.status,
            }
            for a in articles
        ],
    }


@router.post("", status_code=201)
def submit_human_review(body: HumanReviewCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if body.target_type == "report":
        target = db.get(Report, body.target_id)
        if target is None:
            raise HTTPException(status_code=404, detail="report not found")
        if body.verdict == "pass":
            target.status = "reviewing"  # 通过后由 publish 接口正式发布
        elif body.verdict == "fail":
            target.status = "rejected"
        else:
            target.status = "draft"
    elif body.target_type == "article":
        target = db.get(Article, body.target_id)
        if target is None:
            raise HTTPException(status_code=404, detail="article not found")
        if body.verdict == "pass":
            target.status = "reviewed"
        elif body.verdict == "fail":
            target.status = "rejected"
        else:
            target.status = "analyzed"
    else:
        raise HTTPException(status_code=400, detail="一期仅支持 article/report 人工审核")

    review = Review(
        target_type=body.target_type,
        target_id=body.target_id,
        check_type=body.check_type,
        verdict=body.verdict,
        details=body.details or {},
        reviewer_type="human",
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return {"review": review_to_dict(review), "target_status": target.status}
