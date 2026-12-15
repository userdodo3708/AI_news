"""Reviewer Agent（DEVELOPMENT_PLAN §6.2.7）：规则版事实/引用/去重校验。

一期先落地规则通道（reviewer_type='rule'）：
- report：引用编号连续、无悬空引用、引用文章存在、正文非空
- article：要点证据必须能在 chunks/正文中定位、摘要非空、无重复标记
- 结果写 reviews；fail 时报告 rejected / 文章 rejected，needs_revision 时报告退回 draft
LLM 事实核查（fact_check 的语义判定）留待后续里程碑。
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Article, ArticleChunk, Report, ReportCitation, Review
from app.pipeline.evidence import normalize_text
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError
from app.runtime.recorder import record_step
from app.services.search import extract_citation_refs

logger = logging.getLogger(__name__)

Verdict = Literal["pass", "fail", "needs_revision"]
_ORDER = {"pass": 0, "needs_revision": 1, "fail": 2}


def worst_verdict(verdicts: list[Verdict]) -> Verdict:
    if not verdicts:
        return "pass"
    return max(verdicts, key=lambda v: _ORDER[v])


def review_report_citations(db: Session, report: Report) -> tuple[Verdict, dict[str, Any]]:
    citations = db.scalars(
        select(ReportCitation).where(ReportCitation.report_id == report.id).order_by(ReportCitation.ref_no)
    ).all()
    refs_in_text = set(extract_citation_refs(report.content_md))
    refs_in_db = {int(c.ref_no) for c in citations}
    missing = sorted(refs_in_text - refs_in_db)
    orphan = sorted(refs_in_db - refs_in_text)
    gaps: list[int] = []
    if refs_in_db:
        gaps = [n for n in range(1, max(refs_in_db) + 1) if n not in refs_in_db]
    article_ids = [int(c.article_id) for c in citations]
    existing = set()
    if article_ids:
        existing = {int(r[0]) for r in db.execute(select(Article.id).where(Article.id.in_(article_ids))).all()}
    dangling_articles = [aid for aid in article_ids if aid not in existing]
    empty_content = not (report.content_md or "").strip()

    details = {
        "refs_in_text": sorted(refs_in_text),
        "refs_in_db": sorted(refs_in_db),
        "missing_citations": missing,
        "orphan_citations": orphan,
        "gaps": gaps,
        "dangling_article_ids": dangling_articles,
        "content_empty": empty_content,
    }
    if empty_content or missing or orphan or gaps or dangling_articles:
        return "fail", details
    return "pass", details


def review_article_evidence(db: Session, article: Article) -> tuple[Verdict, dict[str, Any]]:
    if not (article.summary or "").strip():
        return "needs_revision", {"reason": "摘要为空"}
    chunks = db.scalars(
        select(ArticleChunk).where(ArticleChunk.article_id == article.id).order_by(ArticleChunk.chunk_index)
    ).all()
    source_text = normalize_text(" ".join(c.content for c in chunks) or (article.body_text or ""))
    points = article.key_points or []
    issues: list[dict[str, Any]] = []
    if not points:
        issues.append({"field": "key_points", "problem": "没有要点"})
    for idx, point in enumerate(points):
        evidence = normalize_text(str((point or {}).get("evidence") or ""))
        if len(evidence) < 8:
            issues.append({"field": f"key_points[{idx}]", "problem": "证据缺失或过短"})
        elif evidence not in source_text:
            issues.append({"field": f"key_points[{idx}]", "problem": "证据无法在原文片段中定位"})
    details = {"issues": issues, "key_points": len(points), "source_chars": len(source_text)}
    if issues:
        return "needs_revision", details
    return "pass", details


def review_dedup(article: Article | None = None) -> tuple[Verdict, dict[str, Any]]:
    if article is None:
        return "pass", {}
    if article.duplicate_of is not None:
        return "fail", {"duplicate_of": int(article.duplicate_of)}
    return "pass", {}


def _update_target_status(db: Session, target_type: str, target: Any, verdict: Verdict) -> None:
    if target_type == "report":
        target.status = "rejected" if verdict == "fail" else "draft" if verdict == "needs_revision" else "reviewing"
    elif target_type == "article":
        target.status = "rejected" if verdict == "fail" else "reviewed" if verdict == "pass" else "analyzed"


class ReviewerAgent:
    name = "reviewer"

    def __init__(self, *, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def run(self, ctx: AgentContext, action: str = "review", **_: Any) -> dict[str, Any]:
        if action != "review":
            raise AgentError(f"reviewer 不支持动作 {action!r}")
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        db = ctx.db
        params = ctx.params or {}
        target_type = str(params.get("target_type") or self._infer_target_type(ctx))
        target_id = params.get("target_id") or self._infer_target_id(ctx, target_type)
        if not target_id:
            raise AgentError("缺少 target_id")
        target_id = int(target_id)
        check_types = params.get("check_types") or ["citation_check", "dedup_check"]
        if isinstance(check_types, str):
            check_types = [check_types]

        target: Any
        if target_type == "report":
            target = db.get(Report, target_id)
        elif target_type == "article":
            target = db.get(Article, target_id)
        else:
            raise AgentError(f"暂不支持 target_type={target_type!r}（一期支持 report/article）")
        if target is None:
            raise AgentError(f"{target_type} {target_id} 不存在")

        results: list[dict[str, Any]] = []
        for check_type in check_types:
            verdict, details = self._run_check(db, target_type, target, str(check_type))
            db.add(
                Review(
                    target_type=target_type,
                    target_id=target_id,
                    check_type=str(check_type),
                    verdict=verdict,
                    details=details,
                    reviewer_type="rule",
                    agent_run_id=ctx.run_id,
                )
            )
            db.commit()
            record_step(
                db,
                ctx.run_id,
                agent_name="reviewer",
                tool_name=str(check_type),
                input={"target_type": target_type, "target_id": target_id},
                output={"verdict": verdict, "details": details},
            )
            ctx.step_no += 1
            results.append({"check_type": str(check_type), "verdict": verdict, "details": details})

        overall = worst_verdict([r["verdict"] for r in results])  # type: ignore[list-item]
        _update_target_status(db, target_type, target, overall)
        db.commit()
        return {
            "target_type": target_type,
            "target_id": target_id,
            "verdict": overall,
            "checks": results,
            "target_status": target.status,
        }

    @staticmethod
    def _infer_target_type(ctx: AgentContext) -> str:
        upstream = ctx.upstream or {}
        for payload in upstream.values():
            if isinstance(payload, dict) and payload.get("report_id"):
                return "report"
        return "report"

    @staticmethod
    def _infer_target_id(ctx: AgentContext, target_type: str) -> int | None:
        for payload in (ctx.upstream or {}).values():
            if isinstance(payload, dict) and payload.get("report_id") and target_type == "report":
                return int(payload["report_id"])
            if isinstance(payload, dict) and payload.get("article_id") and target_type == "article":
                return int(payload["article_id"])
        return None

    def _run_check(self, db: Session, target_type: str, target: Any, check_type: str) -> tuple[Verdict, dict[str, Any]]:
        if check_type == "citation_check":
            if target_type == "report":
                return review_report_citations(db, target)
            return review_article_evidence(db, target)
        if check_type == "fact_check":
            if target_type == "report":
                return review_report_citations(db, target)
            return review_article_evidence(db, target)
        if check_type == "dedup_check":
            return review_dedup(target if target_type == "article" else None)
        if check_type == "human_review":
            raise AgentError("human_review 由人工审核接口写入，不由 Reviewer Agent 自动执行")
        raise AgentError(f"未知 check_type={check_type!r}")
