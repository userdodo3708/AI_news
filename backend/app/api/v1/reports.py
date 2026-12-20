"""报告接口（DEVELOPMENT_PLAN §7.5）。"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import require_editor
from app.db.models import Article, Report, ReportCitation, Review, User
from app.db.session import get_db
from app.services.runs import create_run, submit_run

router = APIRouter(prefix="/reports", tags=["reports"])


def report_to_dict(report: Report, *, citations: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "id": report.id,
        "report_type": report.report_type,
        "title": report.title,
        "period_start": report.period_start.isoformat() if report.period_start else None,
        "period_end": report.period_end.isoformat() if report.period_end else None,
        "topic_id": report.topic_id,
        "status": report.status,
        "agent_run_id": report.agent_run_id,
        "published_at": report.published_at.isoformat() if report.published_at else None,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "content_md": report.content_md,
        "citations": citations or [],
    }


class ReportCreate(BaseModel):
    report_type: Literal["daily", "weekly", "topic"] = "daily"
    period_start: date | None = None
    period_end: date | None = None
    topic_id: int | None = Field(default=None, ge=1)
    focus: str | None = Field(default=None, max_length=500)


@router.get("")
def list_reports(
    report_type: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    stmt = select(Report).order_by(Report.id.desc()).offset(offset).limit(limit)
    if report_type:
        stmt = stmt.where(Report.report_type == report_type)
    if status:
        stmt = stmt.where(Report.status == status)
    reports = db.scalars(stmt).all()
    counts = dict(
        db.execute(
            select(ReportCitation.report_id, func.count())
            .where(ReportCitation.report_id.in_([r.id for r in reports]))
            .group_by(ReportCitation.report_id)
        ).all()
    ) if reports else {}
    items = []
    for report in reports:
        data = report_to_dict(report)
        data.pop("content_md", None)
        data["citation_count"] = int(counts.get(report.id, 0))
        items.append(data)
    return {"items": items, "limit": limit, "offset": offset}


@router.get("/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    citations = [
        {
            "ref_no": citation.ref_no,
            "article_id": article.id,
            "title": article.title,
            "url": article.url,
            "published_at": article.published_at.isoformat() if article.published_at else None,
        }
        for citation, article in db.execute(
            select(ReportCitation, Article)
            .join(Article, Article.id == ReportCitation.article_id)
            .where(ReportCitation.report_id == report_id)
            .order_by(ReportCitation.ref_no)
        ).all()
    ]
    return report_to_dict(report, citations=citations)


@router.post("", status_code=202)
def create_report(
    body: ReportCreate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if body.report_type == "topic":
        goal = "生成专题报告"
        if body.topic_id:
            goal = f"{goal} topic_id={body.topic_id}"
        if body.focus:
            goal = f"{goal}：{body.focus}"
    else:
        goal = f"生成{'周报' if body.report_type == 'weekly' else '每日简报'}"
        if body.focus:
            goal = f"{goal}：{body.focus}"
    run = create_run(db, goal=goal, trigger_type="user", user_id=int(user.id))
    queued = submit_run(run.id)
    return {"run_id": run.id, "status": run.status, "enqueued": queued, "goal": goal}


@router.post("/{report_id}/publish")
def publish_report(
    report_id: int,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    if report.status != "reviewing":
        raise HTTPException(status_code=409, detail=f"当前状态不可发布: {report.status}")
    failed = db.scalar(
        select(Review.id)
        .where(Review.target_type == "report", Review.target_id == report_id, Review.verdict == "fail")
        .limit(1)
    )
    if failed is not None:
        raise HTTPException(status_code=409, detail="存在未通过的审核记录，请先处理")
    report.status = "published"
    report.published_at = datetime.now(UTC)
    db.commit()
    db.refresh(report)
    return report_to_dict(report)
