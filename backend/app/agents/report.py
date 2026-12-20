"""Report Agent（DEVELOPMENT_PLAN §6.2.6）：日报/周报基础版 + 带引用问答。

- 日报/周报：从已分析文章生成 Markdown（编号引用 [n]），写 reports/report_citations，状态 reviewing。
- 问答：调用混合检索 + 强模型，输出带引用回答（§6.5）。
- 基础版采用确定性模板，避免报告引入原文之外的事实；强模型只用于问答。
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.llm import LLMClient, LLMError
from app.core.observability import current_scope, get_tracer, trace_scope
from app.db.models import (
    Article,
    ArticleChunk,
    ArticleEntity,
    ArticleTopic,
    Entity,
    Event,
    KnowledgeCitation,
    KnowledgeItem,
    Report,
    ReportCitation,
    Source,
    Topic,
    TrendSignal,
)
from app.prompts.report import PROMPT_VERSION as INTERPRET_PROMPT_VERSION
from app.prompts.report import (
    TOPIC_EDITOR_PROMPT_VERSION,
    TOPIC_EDITOR_SYSTEM,
)
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError, AgentNotImplementedError
from app.runtime.recorder import record_step
from app.services.interpretation import (
    INTERPRET_REPORT_PREFIX,
    ArticleMaterial,
    build_interpret_messages,
    fallback_interpretation,
    parse_interpretation,
    render_interpretation_markdown,
)
from app.services.search import SearchError, SearchFilters, answer_question

logger = logging.getLogger(__name__)

CATEGORY_LABELS = {
    "model": "模型发布",
    "paper": "论文研究",
    "tool": "工具与产品",
    "open_source": "开源项目",
    "funding": "融资动态",
    "policy": "政策法规",
    "application": "应用落地",
    "infra": "基础设施",
    "research": "研究进展",
    "other": "其他",
}

REPORT_TYPE_LABELS = {"daily": "每日简报", "weekly": "周报", "topic": "专题报告", "custom": "定制报告"}

TREND_TYPE_LABELS = {
    "emerging": "新兴话题",
    "surging": "热度飙升",
    "declining": "热度衰退",
    "co_occurrence": "实体共现",
}


@dataclass(frozen=True)
class ReportArticle:
    article_id: int
    title: str
    url: str
    summary: str
    category: str
    final_score: float
    published_at: date | None
    source_name: str
    credibility_tier: int


def resolve_period(report_type: str, params: dict[str, Any], tz_name: str = "Asia/Shanghai") -> tuple[date, date]:
    """解析报告周期；daily=当天，weekly=最近 7 天。"""
    today = datetime.now(ZoneInfo(tz_name)).date()
    start = params.get("period_start")
    end = params.get("period_end")
    if isinstance(start, str):
        start = date.fromisoformat(start)
    if isinstance(end, str):
        end = date.fromisoformat(end)
    if start and end:
        return start, end
    if report_type == "weekly":
        return today - timedelta(days=6), today
    if report_type == "topic":
        return today - timedelta(days=13), today
    if report_type == "daily":
        return today, today
    return start or today, end or today


def _as_date(value: datetime | None) -> date | None:
    return value.date() if value else None


def _rewrite_article_refs(text: str, ref_map: dict[int, int]) -> str:
    """把趋势/知识文本里的 [article_id] 改写为报告引用号 [n]；无法映射的引用移除。"""
    def repl(match: re.Match[str]) -> str:
        article_id = int(match.group(1))
        ref = ref_map.get(article_id)
        return f"[{ref}]" if ref else ""

    return re.sub(r"\[(\d+)\]", repl, text or "")


def find_article_interpretation_report(
    db: Session, article_id: int, *, only_open: bool = False
) -> Report | None:
    """查找某篇文章的单篇解读报告（report_type='custom' 且标题以「单篇解读｜」开头）。"""
    stmt = (
        select(Report)
        .join(ReportCitation, ReportCitation.report_id == Report.id)
        .where(
            Report.report_type == "custom",
            Report.title.like(f"{INTERPRET_REPORT_PREFIX}%"),
            ReportCitation.article_id == article_id,
        )
    )
    if only_open:
        stmt = stmt.where(Report.status.in_(("draft", "reviewing")))
    return db.scalar(stmt.order_by(Report.id.desc()).limit(1))


def _render_topic_report(
    start: date,
    end: date,
    items: list[ReportArticle],
    *,
    focus: str | None = None,
    editorial: str | None = None,
) -> tuple[str, str, list[ReportArticle]]:
    """专题报告模板：编辑摘要（LLM 或模板降级）+ 时间线 + 对比表 + 待证实 + 引用列表。"""
    label = (focus or "专题").strip() or "专题"
    title = f"AI Radar 专题报告｜{label}｜{start.isoformat()} ~ {end.isoformat()}"
    if not items:
        return title, f"# {title}\n\n本期没有达到分数阈值的相关资讯。\n", []
    ref_map = {item.article_id: idx for idx, item in enumerate(items, start=1)}
    unverified = [item for item in items if item.credibility_tier >= 3]
    lines = [
        f"# {title}",
        "",
        f"> 专题：{label}；覆盖 {len(items)} 篇已分析资讯（周期 {start.isoformat()} ~ {end.isoformat()}）。",
        "",
        "## 编辑摘要",
        "",
    ]
    if editorial and editorial.strip():
        lines.append(editorial.strip())
    else:
        top = items[0]
        lines.append(f"本期共收录 {len(items)} 篇相关资讯，其中《{top.title}》评分最高[{ref_map[top.article_id]}]。")
    lines.extend(["", "## 时间线", ""])
    timeline = sorted(items, key=lambda i: (i.published_at or date.min, i.article_id))
    for item in timeline:
        when = item.published_at.isoformat() if item.published_at else "日期未知"
        lines.append(
            f"- **{when}** — [{item.title}]({item.url})（{item.source_name}，T{item.credibility_tier}，"
            f"{item.final_score:.2f} 分）[{ref_map[item.article_id]}]"
        )
    lines.extend(["", "## 对比与观察", "", "| 引用 | 标题 | 来源 | 分类 | 评分 | 要点 |", "|---|---|---|---|---|---|"])
    for item in items:
        summary = (item.summary or "").replace("\n", " ").replace("|", "/").strip()[:120]
        lines.append(
            f"| [{ref_map[item.article_id]}] | [{item.title}]({item.url}) | {item.source_name}（T{item.credibility_tier}） | "
            f"{CATEGORY_LABELS.get(item.category, item.category)} | {item.final_score:.2f} | {summary} |"
        )
    lines.append("")
    if unverified:
        lines.extend(["## 待证实", "", "> 以下资讯仅有 T3/T4 来源，尚未获得一手来源交叉印证，请谨慎引用。", ""])
        for item in unverified:
            lines.append(
                f"- [{item.title}]({item.url})（{item.source_name}，T{item.credibility_tier}）[{ref_map[item.article_id]}]"
            )
        lines.append("")
    lines.extend(["## 引用列表", ""])
    for item in items:
        published = item.published_at.isoformat() if item.published_at else "日期未知"
        lines.append(
            f"[{ref_map[item.article_id]}] [{item.title}]({item.url}) — {item.source_name}"
            f"（T{item.credibility_tier}）— {published}"
        )
    lines.append("")
    return title, "\n".join(lines), items


def render_report(
    report_type: str,
    start: date,
    end: date,
    items: list[ReportArticle],
    *,
    trends: list[dict[str, Any]] | None = None,
    knowledge: list[dict[str, Any]] | None = None,
    focus: str | None = None,
    editorial: str | None = None,
) -> tuple[str, str, list[ReportArticle]]:
    """渲染 Markdown；返回 (标题, 正文, 引用文章列表)。"""
    if report_type == "topic":
        return _render_topic_report(start, end, items, focus=focus, editorial=editorial)
    label = REPORT_TYPE_LABELS.get(report_type, "报告")
    if report_type == "daily":
        title = f"AI Radar 每日简报｜{start.isoformat()}"
    else:
        title = f"AI Radar {label}｜{start.isoformat()} ~ {end.isoformat()}"
    if not items:
        return title, f"# {title}\n\n本期没有达到分数阈值的资讯。\n", []

    ref_map = {item.article_id: idx for idx, item in enumerate(items, start=1)}
    unverified = [i for i in items if i.credibility_tier >= 3]
    verified = [i for i in items if i.credibility_tier < 3]
    top = verified[: 5 if report_type == "daily" else 8]

    lines = [f"# {title}", "", f"> 覆盖 {len(items)} 篇已分析资讯（周期 {start.isoformat()} ~ {end.isoformat()}）。", ""]
    lines.append("## 今日要闻" if report_type == "daily" else "## 本周要闻")
    lines.append("")
    if top:
        for idx, item in enumerate(top, start=1):
            ref = ref_map[item.article_id]
            score = f"{item.final_score:.2f}"
            lines.append(
                f"{idx}. **[{item.title}]({item.url})** —— {item.summary.strip()[:220]}"
                f"（{CATEGORY_LABELS.get(item.category, item.category)} · {score} 分）[{ref}]"
            )
    else:
        lines.append("- 本期没有 T1/T2 来源的要闻。")
    lines.append("")

    lines.append("## 分领域速览")
    lines.append("")
    seen_categories: set[str] = set()
    for item in items:
        if item.category in seen_categories:
            continue
        seen_categories.add(item.category)
        bucket = [i for i in items if i.category == item.category][:5]
        lines.append(f"### {CATEGORY_LABELS.get(item.category, item.category)}")
        for entry in bucket:
            ref = ref_map[entry.article_id]
            lines.append(f"- [{entry.title}]({entry.url})（{entry.source_name}，{entry.final_score:.2f} 分）[{ref}]")
        lines.append("")

    if trends:
        lines.append("## 趋势信号")
        lines.append("")
        for signal in trends:
            label = TREND_TYPE_LABELS.get(str(signal.get("trend_type") or ""), str(signal.get("trend_type") or ""))
            name = str(signal.get("name") or "")
            explanation = _rewrite_article_refs(str(signal.get("explanation") or ""), ref_map).strip()
            if not explanation:
                continue
            lines.append(f"- **{label}｜{name}** —— {explanation}")
        lines.append("")

    if knowledge:
        lines.append("## 知识沉淀")
        lines.append("")
        for item in knowledge:
            content = _rewrite_article_refs(str(item.get("content") or "").replace("\n", " "), ref_map)
            refs = "".join(f"[{ref}]" for ref in item.get("refs") or [])
            lines.append(f"- **{item.get('title', '')}** —— {content[:180]}{refs}")
        lines.append("")

    if unverified:
        lines.append("## 待证实")
        lines.append("")
        lines.append("> 以下资讯仅有 T3/T4 来源，尚未获得一手来源交叉印证，请谨慎引用。")
        lines.append("")
        for item in unverified:
            ref = ref_map[item.article_id]
            lines.append(f"- [{item.title}]({item.url})（{item.source_name}，T{item.credibility_tier}）[{ref}]")
        lines.append("")

    lines.append("## 引用列表")
    lines.append("")
    for item in items:
        published = item.published_at.isoformat() if item.published_at else "日期未知"
        lines.append(
            f"[{ref_map[item.article_id]}] [{item.title}]({item.url}) — {item.source_name}"
            f"（T{item.credibility_tier}）— {published}"
        )
    lines.append("")
    return title, "\n".join(lines), items


class ReportAgent:
    name = "report"

    def __init__(self, *, settings: Settings | None = None, llm: Any = None, embeddings: Any = None) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or LLMClient(self.settings)
        self.embeddings = embeddings

    def run(self, ctx: AgentContext, action: str = "generate_report", **_: Any) -> dict[str, Any]:
        if action == "qa":
            return self._qa(ctx)
        if action == "interpret_article":
            return self._interpret(ctx)
        if action in ("generate_report", "daily_report", "weekly_report"):
            params = dict(ctx.params or {})
            if action == "daily_report":
                params["report_type"] = "daily"
            elif action == "weekly_report":
                params["report_type"] = "weekly"
            return self._generate(ctx, params)
        raise AgentNotImplementedError(f"report 不支持动作 {action!r}")

    # ------------------------------------------------------------------ report
    def _generate(self, ctx: AgentContext, params: dict[str, Any]) -> dict[str, Any]:
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        db = ctx.db
        report_type = str(params.get("report_type") or "daily")
        if report_type not in REPORT_TYPE_LABELS:
            report_type = "daily"
        start, end = resolve_period(report_type, params, self.settings.app_timezone)
        min_score = float(params.get("min_score") or 40)
        topic_id = params.get("topic_id")
        topic_id = int(topic_id) if topic_id else None
        focus = str(params.get("focus") or "").strip()
        topic = db.get(Topic, topic_id) if topic_id else None
        topic_name = topic.name if topic is not None else None

        focus_filter = focus if (report_type == "topic" and topic_id is None) else None
        rows = self._select_articles(db, start, end, min_score, topic_id, focus_filter)
        items = [
            ReportArticle(
                article_id=int(article.id),
                title=article.title,
                url=article.url,
                summary=article.summary,
                category=article.category or "other",
                final_score=float(article.final_score or 0),
                published_at=_as_date(article.published_at or article.analyzed_at),
                source_name=source.name,
                credibility_tier=int(source.credibility_tier),
            )
            for article, source in rows
        ]
        editorial_meta: dict[str, Any] = {"method": "template", "model_version": None, "prompt_version": None}
        if report_type == "topic":
            editorial, editorial_meta = self._topic_editorial(
                ctx, db, items, focus or topic_name or "专题", topic_name
            )
            title, content, cited = render_report(
                "topic", start, end, items, focus=focus or topic_name, editorial=editorial
            )
        else:
            title, content, cited = self._render(db, report_type, start, end, items)

        report = db.scalar(
            select(Report)
            .where(
                Report.report_type == report_type,
                Report.period_start == start,
                Report.period_end == end,
                Report.status.in_(("draft", "reviewing")),
            )
            .order_by(Report.id.desc())
        )
        if report is None:
            report = Report(
                report_type=report_type,
                title=title[:300],
                period_start=start,
                period_end=end,
                topic_id=topic_id,
                content_md=content,
                status="reviewing",
                agent_run_id=ctx.run_id,
            )
            db.add(report)
            db.flush()
        else:
            report.title = title[:300]
            report.content_md = content
            report.status = "reviewing"
            report.agent_run_id = ctx.run_id
            report.topic_id = topic_id
            db.execute(delete(ReportCitation).where(ReportCitation.report_id == report.id))

        for idx, item in enumerate(cited, start=1):
            db.add(ReportCitation(report_id=report.id, ref_no=idx, article_id=item.article_id))
        db.commit()

        record_step(
            db,
            ctx.run_id,
            agent_name="report",
            tool_name="generate_report",
            input={
                "report_type": report_type,
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "min_score": min_score,
                "topic_id": topic_id,
            },
            output={
                "report_id": report.id,
                "status": report.status,
                "articles": len(items),
                "citations": len(cited),
                "editorial_method": editorial_meta.get("method"),
            },
        )
        ctx.step_no += 1
        # T-18 报告生成与引用挂载 span（模板化生成，无 LLM 调用；引用完整性由 Reviewer 随后校验）
        scope = current_scope()
        tracer = get_tracer(self.settings)
        if scope and scope.trace_id and tracer.enabled:
            tracer.span(
                scope.trace_id,
                "report.generate_report",
                input={"report_type": report_type, "period_start": start.isoformat(), "period_end": end.isoformat(), "topic_id": topic_id},
                output={
                    "report_id": report.id, "title": report.title, "status": report.status,
                    "citations": len(cited), "articles": len(items),
                },
                metadata={
                    "run_id": ctx.run_id,
                    "report_id": report.id,
                    "report_type": report_type,
                    "period": f"{start.isoformat()}~{end.isoformat()}",
                    "citations": len(cited),
                    "articles": len(items),
                    "dangling_citations": 0,
                    "generation_method": "llm_editorial"
                    if editorial_meta.get("method") == "llm"
                    else "template",
                    "model_version": editorial_meta.get("model_version"),
                    "prompt_version": editorial_meta.get("prompt_version"),
                    "requires_human_review": True,
                },
            ).end()
        return {
            "report_id": report.id,
            "report_type": report_type,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "status": report.status,
            "articles": len(items),
            "citations": len(cited),
            "title": report.title,
            "editorial_method": editorial_meta.get("method"),
        }

    def _render(
        self, db: Session, report_type: str, start: date, end: date, items: list[ReportArticle]
    ) -> tuple[str, str, list[ReportArticle]]:
        trends: list[dict[str, Any]] = []
        knowledge: list[dict[str, Any]] = []
        if report_type == "weekly":
            trends, knowledge, extra_ids = self._load_insights(db, start, end)
            if extra_ids:
                items = self._append_missing_articles(db, items, extra_ids)
        return render_report(report_type, start, end, items, trends=trends, knowledge=knowledge)

    def _load_insights(
        self, db: Session, start: date, end: date
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], set[int]]:
        """周报补充：周期内趋势信号与知识条目，并返回需要纳入引用的文章 id。"""
        tz = ZoneInfo(self.settings.app_timezone)
        start_dt = datetime.combine(start, dtime.min, tzinfo=tz).astimezone(UTC)
        end_dt = datetime.combine(end, dtime.max, tzinfo=tz).astimezone(UTC)
        topics = {int(t.id): t.name for t in db.scalars(select(Topic)).all()}
        entities = {int(e.id): e.canonical_name for e in db.scalars(select(Entity)).all()}
        signals = db.scalars(
            select(TrendSignal)
            .where(TrendSignal.period_end.between(start, end))
            .order_by(TrendSignal.strength.desc().nullslast(), TrendSignal.id.desc())
            .limit(8)
        ).all()
        trends: list[dict[str, Any]] = []
        extra_ids: set[int] = set()
        for signal in signals:
            evidence_ids = [
                int(item["article_id"])
                for item in (signal.evidence or [])
                if isinstance(item, dict) and item.get("article_id")
            ]
            if not evidence_ids:
                continue
            name = ""
            if signal.topic_id is not None:
                name = topics.get(int(signal.topic_id), "")
            elif signal.entity_id is not None:
                name = entities.get(int(signal.entity_id), "")
            trends.append(
                {
                    "trend_type": signal.trend_type,
                    "name": name,
                    "explanation": signal.explanation or "",
                    "evidence": evidence_ids,
                }
            )
            extra_ids.update(evidence_ids)

        knowledge_rows = db.scalars(
            select(KnowledgeItem)
            .join(KnowledgeCitation, KnowledgeCitation.knowledge_item_id == KnowledgeItem.id)
            .join(Article, Article.id == KnowledgeCitation.article_id)
            .where(
                KnowledgeItem.status.in_(("active", "disputed")),
                or_(Article.analyzed_at.between(start_dt, end_dt), Article.published_at.between(start_dt, end_dt)),
            )
            .order_by(KnowledgeItem.id.desc())
            .limit(8)
        ).unique().all()
        knowledge: list[dict[str, Any]] = []
        for item in knowledge_rows:
            article_ids = [
                int(row)
                for row in db.scalars(
                    select(KnowledgeCitation.article_id).where(KnowledgeCitation.knowledge_item_id == item.id)
                ).all()
            ]
            if not article_ids:
                continue
            knowledge.append({"title": item.title, "content": item.content, "refs": article_ids[:3]})
            extra_ids.update(article_ids)
        return trends, knowledge, extra_ids

    @staticmethod
    def _append_missing_articles(
        db: Session, items: list[ReportArticle], extra_ids: set[int]
    ) -> list[ReportArticle]:
        known = {item.article_id for item in items}
        missing = [aid for aid in sorted(extra_ids) if aid not in known]
        if not missing:
            return items
        rows = db.execute(
            select(Article, Source)
            .join(Source, Source.id == Article.source_id)
            .where(Article.id.in_(missing), Article.duplicate_of.is_(None))
        ).all()
        extras = [
            ReportArticle(
                article_id=int(article.id),
                title=article.title,
                url=article.url,
                summary=article.summary,
                category=article.category or "other",
                final_score=float(article.final_score or 0),
                published_at=_as_date(article.published_at or article.analyzed_at),
                source_name=source.name,
                credibility_tier=int(source.credibility_tier),
            )
            for article, source in rows
        ]
        return [*items, *sorted(extras, key=lambda a: a.final_score, reverse=True)]

    def _topic_editorial(
        self,
        ctx: AgentContext,
        db: Session,
        items: list[ReportArticle],
        focus: str,
        topic_name: str | None,
    ) -> tuple[str, dict[str, Any]]:
        """专题报告编辑摘要：强模型只依据编号材料生成并校验 [n] 引用；失败或不可用降级模板。"""
        meta: dict[str, Any] = {"method": "template", "model_version": None, "prompt_version": None}
        if not items:
            return "本期没有达到分数阈值的相关资讯。", meta
        categories = sorted({CATEGORY_LABELS.get(item.category, item.category) for item in items})
        dates = sorted(item.published_at for item in items if item.published_at)
        span = f"{dates[0].isoformat()} 至 {dates[-1].isoformat()}" if dates else "日期未知"
        top = items[0]
        fallback = (
            f"本期专题「{focus}」共收录 {len(items)} 篇相关资讯（{span}），"
            f"覆盖{'、'.join(categories[:4])}等方向；其中《{top.title}》评分最高[1]。"
        )
        available = getattr(self.llm, "available", None)
        if available is None or not available("strong"):
            return fallback, meta
        lines = [f"专题：{focus}" + (f"（主题：{topic_name}）" if topic_name else ""), "材料："]
        for idx, item in enumerate(items, start=1):
            lines.append(
                f"[{idx}] {item.title}｜{item.source_name}（T{item.credibility_tier}）｜"
                f"{item.published_at.isoformat() if item.published_at else '日期未知'}｜"
                f"评分 {item.final_score:.2f}｜{CATEGORY_LABELS.get(item.category, item.category)}｜"
                f"{item.summary.strip()[:400]}"
            )
        messages = [
            {"role": "system", "content": TOPIC_EDITOR_SYSTEM},
            {"role": "user", "content": "\n".join(lines)},
        ]
        started = time.perf_counter()
        try:
            resp = self.llm.chat("strong", messages, max_tokens=400, temperature=0.2)
        except LLMError as exc:
            record_step(
                db,
                ctx.run_id,
                agent_name="report",
                tool_name="topic_editorial",
                status="error",
                error=str(exc)[:500],
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            ctx.step_no += 1
            meta["prompt_version"] = TOPIC_EDITOR_PROMPT_VERSION
            return fallback, meta
        latency_ms = int((time.perf_counter() - started) * 1000)
        ctx.tokens_used += resp.tokens_in + resp.tokens_out
        text = (resp.text or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
            text = re.sub(r"\s*```$", "", text).strip()
        refs = [int(n) for n in re.findall(r"\[(\d+)\]", text)]
        valid = bool(text) and len(text) <= 1200 and bool(refs) and all(1 <= n <= len(items) for n in refs)
        if not valid:
            record_step(
                db,
                ctx.run_id,
                agent_name="report",
                tool_name="topic_editorial",
                input={"focus": focus, "articles": len(items)},
                output={"refs": refs, "chars": len(text)},
                tokens_in=resp.tokens_in,
                tokens_out=resp.tokens_out,
                latency_ms=latency_ms,
                status="error",
                error="编辑摘要引用编号非法或为空，已降级模板",
                cost_usd=resp.cost_usd,
            )
            ctx.step_no += 1
            meta["prompt_version"] = TOPIC_EDITOR_PROMPT_VERSION
            return fallback, meta
        record_step(
            db,
            ctx.run_id,
            agent_name="report",
            tool_name="topic_editorial",
            input={"focus": focus, "articles": len(items)},
            output={"refs": refs, "chars": len(text)},
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            latency_ms=latency_ms,
            cost_usd=resp.cost_usd,
        )
        ctx.step_no += 1
        return text, {
            "method": "llm",
            "model_version": getattr(resp, "model", None),
            "prompt_version": TOPIC_EDITOR_PROMPT_VERSION,
        }

    def _select_articles(
        self,
        db: Session,
        start: date,
        end: date,
        min_score: float,
        topic_id: int | None,
        focus: str | None = None,
    ) -> list[tuple[Article, Source]]:
        tz = ZoneInfo(self.settings.app_timezone)
        start_dt = datetime.combine(start, dtime.min, tzinfo=tz).astimezone(UTC)
        end_dt = datetime.combine(end, dtime.max, tzinfo=tz).astimezone(UTC)
        stmt = (
            select(Article, Source)
            .join(Source, Source.id == Article.source_id)
            .where(
                Article.status.in_(("analyzed", "reviewed")),
                Article.duplicate_of.is_(None),
                or_(
                    Article.published_at.between(start_dt, end_dt),
                    Article.analyzed_at.between(start_dt, end_dt),
                ),
                Article.final_score >= min_score,
            )
            .order_by(Article.final_score.desc(), Article.published_at.desc(), Article.id.desc())
            .limit(30)
        )
        if topic_id:
            stmt = stmt.where(
                Article.id.in_(select(ArticleTopic.article_id).where(ArticleTopic.topic_id == topic_id))
            )
        if focus:
            pattern = f"%{focus[:100]}%"
            stmt = stmt.where(
                or_(
                    Article.title.ilike(pattern),
                    Article.summary.ilike(pattern),
                    Article.summary_zh.ilike(pattern),
                )
            )
        return [(row[0], row[1]) for row in db.execute(stmt).all()]

    # ---------------------------------------------------------- interpretation
    def _load_material(self, db: Session, article: Article) -> tuple[ArticleMaterial, Source | None]:
        source = db.get(Source, article.source_id)
        chunks = db.scalars(
            select(ArticleChunk)
            .where(ArticleChunk.article_id == article.id)
            .order_by(ArticleChunk.chunk_index)
            .limit(4)
        ).all()
        excerpt = " ".join(chunk.content for chunk in chunks)[:2400]
        entities = list(
            db.scalars(
                select(Entity.canonical_name)
                .join(ArticleEntity, ArticleEntity.entity_id == Entity.id)
                .where(ArticleEntity.article_id == article.id)
                .order_by(ArticleEntity.mention_count.desc().nullslast(), Entity.id)
                .limit(12)
            ).all()
        )
        event = db.get(Event, article.event_id) if article.event_id else None
        key_points = [
            {"point": str((item or {}).get("point") or ""), "evidence": str((item or {}).get("evidence") or "")}
            for item in (article.key_points or [])
            if isinstance(item, dict)
        ]
        material = ArticleMaterial(
            article_id=int(article.id),
            title=article.title,
            url=article.url,
            source_name=source.name if source else f"source#{article.source_id}",
            credibility_tier=int(source.credibility_tier) if source else 4,
            category=article.category or "other",
            published_at=article.published_at.isoformat() if article.published_at else None,
            summary=article.summary or "",
            summary_zh=article.summary_zh or "",
            key_points=key_points,
            excerpt=excerpt,
            entities=entities,
            event_status=event.verification_status if event else None,
            event_article_count=int(event.article_count) if event and event.article_count is not None else None,
            final_score=float(article.final_score) if article.final_score is not None else None,
            importance_score=float(article.importance_score) if article.importance_score is not None else None,
            novelty_score=float(article.novelty_score) if article.novelty_score is not None else None,
            credibility_score=float(article.credibility_score) if article.credibility_score is not None else None,
        )
        return material, source

    def _generate_interpretation(
        self, material: ArticleMaterial
    ) -> tuple[dict[str, Any], str, str | None, str | None, int, int, float]:
        """返回 (interpretation, method, degraded_reason, model_version, tokens_in, tokens_out, cost_usd)。"""
        tokens_in = tokens_out = 0
        cost_usd = 0.0
        model_version: str | None = None
        degraded_reason: str | None = None
        interpretation: dict[str, Any] | None = None
        method = "template"
        available = getattr(self.llm, "available", None)
        if available is not None and available("strong"):
            feedback: str | None = None
            for _ in range(2):
                messages = build_interpret_messages(material, feedback=feedback)
                try:
                    resp = self.llm.chat("strong", messages, max_tokens=1200, temperature=0.2, json_mode=True)
                except LLMError as exc:
                    degraded_reason = f"LLM 调用失败: {exc}"[:300]
                    break
                tokens_in += int(resp.tokens_in or 0)
                tokens_out += int(resp.tokens_out or 0)
                cost_usd += float(getattr(resp, "cost_usd", 0.0) or 0.0)
                model_version = resp.model or model_version
                try:
                    interpretation = parse_interpretation(resp.text or "", material)
                    method = "llm"
                    degraded_reason = None
                    break
                except ValueError as exc:
                    degraded_reason = f"输出校验失败: {exc}"[:300]
                    feedback = str(exc)[:500]
        else:
            degraded_reason = "未配置可用的强模型（LLM_STRONG_*）"
        if interpretation is None:
            interpretation = fallback_interpretation(material)
            method = "template"
            degraded_reason = degraded_reason or "模型输出未通过校验"
        return interpretation, method, degraded_reason, model_version, tokens_in, tokens_out, round(cost_usd, 6)

    def _interpret(self, ctx: AgentContext) -> dict[str, Any]:
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        db = ctx.db
        params = ctx.params or {}
        article_id = params.get("article_id")
        if not article_id:
            raise AgentError("缺少 article_id")
        article = db.get(Article, int(article_id))
        if article is None:
            raise AgentError(f"article {article_id} 不存在")
        if article.duplicate_of is not None:
            raise AgentError(f"article {article_id} 为重复条目（duplicate_of={article.duplicate_of}），不可解读")
        if article.status not in ("analyzed", "reviewed"):
            raise AgentError(f"article {article_id} 状态为 {article.status}，仅 analyzed/reviewed 可解读")

        material, source = self._load_material(db, article)
        scope = current_scope()
        trace_id = scope.trace_id if scope else None
        started = time.perf_counter()
        with trace_scope(
            trace_id,
            run_id=ctx.run_id,
            agent="report",
            stage="interpret_article",
            prompt_version=INTERPRET_PROMPT_VERSION,
        ):
            interpretation, method, degraded_reason, model_version, tokens_in, tokens_out, cost_usd = (
                self._generate_interpretation(material)
            )
        latency_ms = int((time.perf_counter() - started) * 1000)
        ctx.tokens_used += tokens_in + tokens_out

        content = render_interpretation_markdown(
            material,
            interpretation,
            generation_method=method,
            degraded_reason=degraded_reason if method == "template" else None,
        )
        tz = ZoneInfo(self.settings.app_timezone)
        anchor_dt = article.published_at or article.analyzed_at or article.created_at or datetime.now(UTC)
        if anchor_dt.tzinfo is None:
            anchor_dt = anchor_dt.replace(tzinfo=UTC)
        anchor_date = anchor_dt.astimezone(tz).date()
        title = f"{INTERPRET_REPORT_PREFIX}{article.title}"[:300]

        report = find_article_interpretation_report(db, int(article.id), only_open=True)
        if report is None:
            report = Report(
                report_type="custom",
                title=title,
                period_start=anchor_date,
                period_end=anchor_date,
                content_md=content,
                status="reviewing",
                agent_run_id=ctx.run_id,
            )
            db.add(report)
            db.flush()
        else:
            report.title = title
            report.period_start = anchor_date
            report.period_end = anchor_date
            report.content_md = content
            report.status = "reviewing"
            report.agent_run_id = ctx.run_id
            db.execute(delete(ReportCitation).where(ReportCitation.report_id == report.id))
        db.add(ReportCitation(report_id=report.id, ref_no=1, article_id=article.id))
        db.commit()
        db.refresh(report)

        record_step(
            db,
            ctx.run_id,
            agent_name="report",
            tool_name="interpret_article",
            input={"article_id": article.id, "prompt_version": INTERPRET_PROMPT_VERSION},
            output={
                "report_id": report.id,
                "generation_method": method,
                "degraded_reason": degraded_reason,
                "recommendation": interpretation.get("recommendation"),
                "evidence_dropped": interpretation.get("evidence_dropped", 0),
                "citations": 1,
            },
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
        )
        ctx.step_no += 1

        tracer = get_tracer(self.settings)
        if trace_id and tracer.enabled:
            tracer.span(
                trace_id,
                "report.interpret_article",
                input={"article_id": article.id, "prompt_version": INTERPRET_PROMPT_VERSION},
                output={
                    "report_id": report.id,
                    "status": report.status,
                    "generation_method": method,
                    "recommendation": interpretation.get("recommendation"),
                    "citations": 1,
                    "evidence_dropped": interpretation.get("evidence_dropped", 0),
                },
                metadata={
                    "run_id": ctx.run_id,
                    "article_id": article.id,
                    "report_id": report.id,
                    "report_type": "custom",
                    "generation_method": method,
                    "model_version": model_version,
                    "prompt_version": INTERPRET_PROMPT_VERSION,
                    "degraded_reason": degraded_reason,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "latency_ms": latency_ms,
                },
            ).end()

        citation = {
            "ref_no": 1,
            "article_id": article.id,
            "title": article.title,
            "url": article.url,
            "source_name": source.name if source else None,
            "credibility_tier": int(source.credibility_tier) if source else None,
            "published_at": article.published_at.isoformat() if article.published_at else None,
        }
        return {
            "article_id": int(article.id),
            "report_id": int(report.id),
            "status": report.status,
            "generation_method": method,
            "degraded_reason": degraded_reason,
            "model_version": model_version,
            "prompt_version": INTERPRET_PROMPT_VERSION,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "interpretation": interpretation,
            "content_md": content,
            "citations": [citation],
        }

    # ---------------------------------------------------------------------- qa
    def _qa(self, ctx: AgentContext) -> dict[str, Any]:
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        params = ctx.params or {}
        question = str(params.get("question") or ctx.goal or "").strip()
        filters = SearchFilters(
            category=params.get("category"),
            source_id=int(params["source_id"]) if params.get("source_id") else None,
            topic_id=int(params["topic_id"]) if params.get("topic_id") else None,
            entity_id=int(params["entity_id"]) if params.get("entity_id") else None,
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
            min_score=float(params["min_score"]) if params.get("min_score") is not None else None,
        )
        scope = current_scope()
        try:
            with trace_scope(
                scope.trace_id if scope else None,
                run_id=ctx.run_id,
                agent="qa",
                stage="answer",
                prompt_version="qa.v1",
            ):
                result = answer_question(
                    ctx.db,
                    self.settings,
                    self.llm,
                    question,
                    filters=filters,
                    top_k=int(params.get("top_k") or 8),
                    embeddings=self.embeddings,
                )
        except SearchError as exc:
            raise AgentError(str(exc)) from exc
        ctx.tokens_used += int(result["tokens_in"]) + int(result["tokens_out"])
        record_step(
            ctx.db,
            ctx.run_id,
            agent_name="report",
            tool_name="qa",
            input={
                "question": question,
                "top_k": int(params.get("top_k") or 8),
                "filters": {k: v for k, v in params.items() if k in ("category", "source_id", "topic_id", "entity_id", "min_score")},
            },
            output={
                "retrieved": result["retrieved"],
                "citations": len(result["citations"]),
                "answer_chars": len(result["answer"]),
            },
            tokens_in=int(result["tokens_in"]),
            tokens_out=int(result["tokens_out"]),
            cost_usd=float(result.get("cost_usd") or 0.0),
        )
        ctx.step_no += 1
        return result
