"""Analyst Agent（DEVELOPMENT_PLAN §6.2.3 / §6.4）：
粗筛（small）→ 分类/忠实摘要与要点/评分（medium）→ 证据校验 → 分块 + 向量化 + L4 去重 →
实体与关系抽取（medium，仅 final_score ≥ 60）→ 落库 articles / article_chunks / entities / article_entities / entity_relations。

不调用工具循环：固定流水线 + 每次 LLM 调用严格 JSON 校验（不合法重试 1 次），每阶段写 agent_steps。
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.embeddings import EmbeddingClient, EmbeddingError
from app.core.llm import LLMClient, LLMError, LLMResponse, extract_json
from app.core.observability import current_scope, get_tracer, summarize_messages, suppress_auto_generation
from app.core.storage import download_snapshot
from app.db.models import (
    Article,
    ArticleChunk,
    ArticleEntity,
    Entity,
    EntityRelation,
    RawDocument,
    Source,
)
from app.pipeline.chunking import chunk_text
from app.pipeline.evidence import validate_key_points
from app.pipeline.tokenizer import tokenize_for_tsv
from app.prompts.analyst import ANALYZE_SYSTEM, EXTRACT_SYSTEM, PROMPT_VERSION, SCREEN_SYSTEM
from app.runtime.context import AgentContext
from app.runtime.errors import (
    AgentError,
    AgentNotImplementedError,
    AgentOutputError,
    BudgetExceeded,
    MaxStepsExceeded,
)
from app.runtime.recorder import record_step
from app.services.scoring import credibility_score, decide, final_score

logger = logging.getLogger(__name__)

Category = Literal["model", "paper", "tool", "open_source", "funding", "policy", "application", "infra", "research", "other"]
EntityType = Literal[
    "company", "organization", "person", "model", "product", "technology",
    "dataset", "repo", "paper", "benchmark", "regulation",
]
EntityRole = Literal["subject", "mentioned", "author", "competitor"]


# ----------------------------------------------------------------- schemas
class ScreenResult(BaseModel):
    is_ai_relevant: bool
    quality_hint: float = Field(ge=0, le=100)
    reason: str = ""


class KeyPointIn(BaseModel):
    point: str
    evidence: str


class AnalysisResult(BaseModel):
    summary: str = Field(min_length=1)
    summary_zh: str = ""
    key_points: list[KeyPointIn] = Field(default_factory=list)
    category: Category = "other"
    tags: list[str] = Field(default_factory=list)
    importance_score: float = Field(ge=0, le=100)
    importance_reason: str = ""
    novelty_score: float = Field(ge=0, le=100)
    novelty_reason: str = ""


class ExtractedEntity(BaseModel):
    name: str = Field(min_length=1)
    canonical_name: str = ""
    type: EntityType = "technology"
    role: EntityRole = "mentioned"
    mention_count: int = Field(default=1, ge=1)
    confidence: float = Field(default=0.8, ge=0, le=1)


class ExtractedRelation(BaseModel):
    subject: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    object: str = Field(min_length=1)
    confidence: float = Field(default=0.8, ge=0, le=1)


class ExtractionResult(BaseModel):
    entities: list[ExtractedEntity] = Field(default_factory=list)
    relations: list[ExtractedRelation] = Field(default_factory=list)


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


def _dec(value: float, places: int = 2) -> Decimal:
    return Decimal(str(round(float(value), places)))


class AnalystAgent:
    name = "analyst"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        llm: Any = None,
        embeddings: Any = None,
        content_loader: Any = None,
        sleep: Any = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or LLMClient(self.settings)
        self._embeddings = embeddings
        self._content_loader = content_loader
        self._sleep = sleep

    @property
    def embeddings(self) -> Any:
        if self._embeddings is None:
            self._embeddings = EmbeddingClient(self.settings, sleep=self._sleep)
        return self._embeddings

    # ------------------------------------------------------------------ entry
    def run(self, ctx: AgentContext, action: str = "analyze_batch", **_: Any) -> dict[str, Any]:
        if action != "analyze_batch":
            raise AgentNotImplementedError(f"analyst 不支持动作 {action!r}")
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        db = ctx.db
        params = ctx.params or {}
        limit = int(params.get("limit") or self.settings.analyst_batch_limit)
        docs = self._select_documents(db, params, limit)

        outcomes: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        skipped_dedup = 0
        for doc in docs:
            if ctx.step_no >= ctx.max_steps:
                raise MaxStepsExceeded(f"节点 analyst 超过最大步数 {ctx.max_steps}")
            if ctx.tokens_used >= ctx.token_budget:
                raise BudgetExceeded(f"任务 token 预算耗尽（已用 {ctx.tokens_used}）")
            if (doc.raw_meta or {}).get("dedup"):
                skipped_dedup += 1
                continue
            try:
                outcome = self._analyze_one(ctx, db, doc)
                outcomes.append(outcome)
                self._trace_evidence(ctx, outcome)
            except (BudgetExceeded, MaxStepsExceeded, AgentNotImplementedError):
                raise
            except Exception as exc:  # noqa: BLE001  单篇失败不影响整批
                db.rollback()
                logger.warning("raw_document %s 分析失败: %s", doc.id, exc)
                record_step(
                    db,
                    ctx.run_id,
                    agent_name="analyst",
                    tool_name="analyze_document",
                    input={"raw_document_id": doc.id},
                    status="error",
                    error=f"{type(exc).__name__}: {exc}"[:1500],
                )
                ctx.step_no += 1
                failures.append({"raw_document_id": doc.id, "error": f"{type(exc).__name__}: {exc}"[:300]})

        statuses = [o.get("status") for o in outcomes]
        return {
            "documents_scanned": len(docs),
            "analyzed": statuses.count("analyzed"),
            "rejected": statuses.count("rejected"),
            "l4_duplicates": sum(1 for o in outcomes if o.get("stage") == "l4_duplicate"),
            "skipped_marked_duplicates": skipped_dedup,
            "failures": failures,
            "results": outcomes,
        }

    # -------------------------------------------------------------- selection
    @staticmethod
    def _select_documents(db: Session, params: dict[str, Any], limit: int) -> list[RawDocument]:
        ids = params.get("raw_document_ids")
        if ids:
            stmt = select(RawDocument).where(RawDocument.id.in_([int(i) for i in ids])).order_by(RawDocument.id)
            docs = list(db.scalars(stmt).all())
            return docs[:limit] if limit else docs
        stmt = (
            select(RawDocument)
            .outerjoin(Article, Article.raw_document_id == RawDocument.id)
            .where(Article.id.is_(None))
            .order_by(RawDocument.id)
            .limit(limit)
        )
        return list(db.scalars(stmt).all())

    def _load_content(self, doc: RawDocument) -> str:
        if self._content_loader is not None:
            return str(self._content_loader(doc) or "")
        text_body = download_snapshot(self.settings, doc.snapshot_path)
        if text_body:
            return text_body
        return str((doc.raw_meta or {}).get("summary") or "")

    # ------------------------------------------------------------- LLM helper
    def _chat_retry(self, tier: str, messages: list[dict[str, Any]], *, max_tokens: int, temperature: float) -> LLMResponse:
        attempts = max(1, int(self.settings.llm_max_retries or 3))
        last: LLMError | None = None
        for attempt in range(1, attempts + 1):
            try:
                return self.llm.chat(tier, messages, max_tokens=max_tokens, temperature=temperature, json_mode=True)
            except LLMError as exc:
                last = exc
                if not exc.retryable or attempt >= attempts:
                    break
                self._sleep(min(16.0, 1.0 * (4 ** (attempt - 1))))
        raise last or LLMError("LLM 调用失败")

    def _llm_json(
        self,
        ctx: AgentContext,
        *,
        tier: str,
        stage: str,
        system: str,
        user: str,
        schema_cls: type[BaseModel],
        max_tokens: int = 1600,
        retry_hint: str | None = None,
        trace_output_fn: Callable[[Any], dict[str, Any]] | None = None,
        trace_metadata: dict[str, Any] | None = None,
    ) -> tuple[Any, LLMResponse]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        scope = current_scope()
        tracer = get_tracer(self.settings)
        trace_id = scope.trace_id if scope else None
        base_meta: dict[str, Any] = {
            "run_id": ctx.run_id,
            "agent_name": "analyst",
            "prompt_version": PROMPT_VERSION,
            "tier": tier,
            "provider": self.settings.llm(tier).provider,
            "model": self.settings.llm(tier).model,
            **(trace_metadata or {}),
        }

        def trace_generation(
            obs_meta: dict[str, Any], *, model: str | None = None, input_data: Any = None, output_data: Any = None,
            usage: dict[str, int] | None = None, level: str | None = None, status_message: str | None = None,
        ) -> None:
            if not trace_id or not tracer.enabled:
                return
            tracer.generation(
                trace_id, f"analyst.{stage}", model=model, input=input_data, output=output_data,
                metadata={**base_meta, **obs_meta}, usage_details=usage, version=PROMPT_VERSION,
                level=level, status_message=status_message,
            ).end()

        for attempt in range(2):
            started = time.perf_counter()
            try:
                with suppress_auto_generation():
                    resp = self._chat_retry(tier, messages, max_tokens=max_tokens, temperature=0.0)
            except LLMError as exc:
                record_step(
                    ctx.db, ctx.run_id, agent_name="analyst", tool_name=stage,
                    input={"prompt_version": PROMPT_VERSION, "tier": tier}, status="error", error=str(exc),
                    latency_ms=int((time.perf_counter() - started) * 1000),
                )
                ctx.step_no += 1
                trace_generation(
                    {"attempt": attempt + 1, "json_valid": False},
                    input_data={"chars": len(user)},
                    level="ERROR",
                    status_message=str(exc)[:300],
                )
                raise AgentError(f"LLM 调用失败（{stage}）: {exc}") from exc
            latency = int((time.perf_counter() - started) * 1000)
            ctx.tokens_used += resp.tokens_in + resp.tokens_out
            usage = {"input": resp.tokens_in, "output": resp.tokens_out, "total": resp.tokens_in + resp.tokens_out}
            try:
                data = extract_json(resp.text)
                if isinstance(schema_cls, type) and issubclass(schema_cls, BaseModel):
                    parsed = schema_cls.model_validate(data)
                else:  # pragma: no cover
                    parsed = data
            except (LLMError, ValidationError) as exc:
                record_step(
                    ctx.db, ctx.run_id, agent_name="analyst", tool_name=stage,
                    input={"prompt_version": PROMPT_VERSION, "tier": tier},
                    output={"raw": resp.text[:800]}, tokens_in=resp.tokens_in, tokens_out=resp.tokens_out,
                    latency_ms=latency, status="error", error=str(exc)[:500],
                    cost_usd=resp.cost_usd,
                )
                ctx.step_no += 1
                trace_generation(
                    {"attempt": attempt + 1, "json_valid": False, "latency_ms": latency, "error": str(exc)[:200]},
                    model=resp.model, input_data={"messages": summarize_messages(messages)}, output_data={"raw": resp.text[:500]},
                    usage=usage, level="ERROR", status_message=str(exc)[:300],
                )
                if attempt == 0:
                    # 输出被截断时仅原样重试往往仍会截断：放宽输出预算并提示压缩结构
                    max_tokens = min(6000, max(1600, max_tokens * 2))
                    hint = retry_hint or "请只输出一个符合要求的 JSON 对象。"
                    messages.append({"role": "assistant", "content": resp.text})
                    messages.append({"role": "user", "content": f"上次输出不合法（{str(exc)[:300]}）。{hint}"})
                    continue
                raise AgentOutputError(f"{stage} 输出连续两次不合法") from exc
            record_step(
                ctx.db, ctx.run_id, agent_name="analyst", tool_name=stage,
                input={"prompt_version": PROMPT_VERSION, "tier": tier, "chars": len(user)},
                output={"model": resp.model, "ok": True},
                tokens_in=resp.tokens_in, tokens_out=resp.tokens_out, latency_ms=latency, status="ok",
                cost_usd=resp.cost_usd,
            )
            ctx.step_no += 1
            output_data = trace_output_fn(parsed) if trace_output_fn else (parsed.model_dump() if hasattr(parsed, "model_dump") else parsed)
            trace_generation(
                {"attempt": attempt + 1, "json_valid": True, "latency_ms": latency, "prompt_version": PROMPT_VERSION},
                model=resp.model, input_data={"messages": summarize_messages(messages)}, output_data=output_data, usage=usage,
            )
            return parsed, resp
        raise AgentOutputError(f"{stage} 输出不合法")  # pragma: no cover

    # -------------------------------------------------------------- analyze one
    def _analyze_one(self, ctx: AgentContext, db: Session, doc: RawDocument) -> dict[str, Any]:
        settings = self.settings
        now = datetime.now(UTC)
        source = db.get(Source, doc.source_id)
        title = (doc.title or "(untitled)").strip()
        content = (self._load_content(doc) or "").strip()

        if len(content) < 20:
            article = self._new_article(doc, source, title, summary=title, status="rejected", model_version=None, now=now)
            article.tags = []
            article.key_points = []
            article.category = "other"
            article.prompt_version = PROMPT_VERSION
            db.add(article)
            db.commit()
            return {"raw_document_id": doc.id, "article_id": article.id, "status": "rejected", "stage": "insufficient_content"}

        source_label = f"{source.name}（T{source.credibility_tier}，权重 {source.source_weight}）" if source else f"source#{doc.source_id}"

        # 1) 粗筛（小模型）
        screen_user = f"来源：{source_label}\n标题：{title}\n正文开头：\n{content[: settings.analyst_screen_max_chars]}"
        screen, screen_resp = self._llm_json(
            ctx, tier="small", stage="screen", system=SCREEN_SYSTEM, user=screen_user, schema_cls=ScreenResult,
            max_tokens=400, retry_hint="请只输出 JSON 对象，reason 不超过 40 字。",
            trace_metadata={"raw_document_id": doc.id},
            trace_output_fn=lambda p: {
                "is_ai_relevant": p.is_ai_relevant,
                "quality_hint": p.quality_hint,
                "reason": p.reason[:200],
                "routed_to_deep_analysis": bool(p.is_ai_relevant and p.quality_hint >= settings.analyst_screen_min_quality),
            },
        )
        if not screen.is_ai_relevant or screen.quality_hint < settings.analyst_screen_min_quality:
            article = self._new_article(
                doc, source, title, summary=title[:500], status="rejected",
                model_version=screen_resp.model or settings.llm("small").model, now=now,
            )
            article.tags, article.key_points, article.category = [], [], "other"
            article.prompt_version = PROMPT_VERSION
            db.add(article)
            db.commit()
            return {
                "raw_document_id": doc.id, "article_id": article.id, "status": "rejected", "stage": "screen",
                "quality_hint": screen.quality_hint, "reason": screen.reason,
            }

        # 2) 分类 / 忠实摘要与要点 / 重要性 & 新颖度评分（中模型）
        body_for_llm = content[: settings.analyst_max_content_chars]
        analyze_user = (
            f"来源：{source_label}\n发布时间：{doc.published_at}\n标题：{title}\n正文：\n{body_for_llm}"
        )
        tier = int(source.credibility_tier) if source else 4

        def _analysis_trace(p: AnalysisResult) -> dict[str, Any]:
            cred_t = credibility_score(tier)
            score_t = final_score(p.importance_score, p.novelty_score, cred_t)
            return {
                "category": p.category,
                "summary_chars": len(p.summary),
                "summary_preview": p.summary[:200],
                "key_points_count": len(p.key_points),
                "importance_score": p.importance_score,
                "novelty_score": p.novelty_score,
                "credibility_score": cred_t,
                "final_score": score_t,
                "decision": decide(score_t).action,
                "scoring_version": "scoring_v1",
            }

        analysis, analyze_resp = self._llm_json(
            ctx, tier="medium", stage="analyze", system=ANALYZE_SYSTEM, user=analyze_user, schema_cls=AnalysisResult, max_tokens=2500,
            trace_metadata={"raw_document_id": doc.id, "scoring_version": "scoring_v1"},
            trace_output_fn=_analysis_trace,
        )
        valid_points, dropped_points = validate_key_points([kp.model_dump() for kp in analysis.key_points], content)
        record_step(
            db, ctx.run_id, agent_name="analyst", tool_name="evidence_check",
            input={"raw_document_id": doc.id, "key_points_in": len(analysis.key_points)},
            output={
                "valid": len(valid_points),
                "dropped": len(dropped_points),
                "dropped_reasons": [d.get("reason") for d in dropped_points],
            },
            status="ok" if len(dropped_points) == 0 else "ok",
        )
        ctx.step_no += 1

        cred = credibility_score(tier)
        score = final_score(analysis.importance_score, analysis.novelty_score, cred)
        decision = decide(score)
        tags = [str(t).strip().lower()[:40] for t in analysis.tags if str(t).strip()][:8]
        summary_zh = analysis.summary_zh.strip() or None
        model_version = analyze_resp.model or settings.llm("medium").model
        dropped_reasons = [str(d.get("reason")) for d in dropped_points]
        evidence_fields = {
            "evidence_total": len(analysis.key_points),
            "evidence_valid": len(valid_points),
            "evidence_dropped": len(dropped_points),
            "evidence_dropped_reasons": dropped_reasons,
        }

        if decision.action == "reject":
            article = self._new_article(
                doc, source, title, summary=analysis.summary.strip(), status="rejected", model_version=model_version, now=now
            )
            article.summary_zh = summary_zh
            article.key_points = valid_points
            article.category = analysis.category
            article.tags = tags
            article.importance_score = _dec(analysis.importance_score)
            article.novelty_score = _dec(analysis.novelty_score)
            article.credibility_score = _dec(cred)
            article.final_score = _dec(score)
            article.prompt_version = PROMPT_VERSION
            db.add(article)
            db.commit()
            return {
                "raw_document_id": doc.id, "article_id": article.id, "status": "rejected", "stage": "score",
                "final_score": score, "decision": decision.action, **evidence_fields,
            }

        # 3) 分块 + 向量化（Embedding）
        chunk_source = content[: settings.analyst_max_content_chars]
        chunks = chunk_text(chunk_source, size=settings.chunk_size_chars, overlap=settings.chunk_overlap_chars)
        if not chunks:
            chunks = [title]
        embed_started = time.perf_counter()
        try:
            vectors = self.embeddings.embed_texts(chunks)
        except EmbeddingError as exc:
            record_step(
                db, ctx.run_id, agent_name="analyst", tool_name="embed_chunks",
                input={"raw_document_id": doc.id, "chunks": len(chunks)}, status="error", error=str(exc),
                latency_ms=int((time.perf_counter() - embed_started) * 1000),
            )
            ctx.step_no += 1
            raise AgentError(f"Embedding 失败: {exc}") from exc
        embed_latency = int((time.perf_counter() - embed_started) * 1000)
        dim = len(vectors[0]) if vectors else 0

        # 4) L4 向量相似度去重（多 chunk 最大相似度 ≥ 阈值 → duplicate_of，不写入 chunks / 不进入知识沉淀）
        duplicate_of, l4_audit = self._find_vector_duplicate(db, vectors)
        if duplicate_of is not None:
            record_step(
                db, ctx.run_id, agent_name="analyst", tool_name="embed_chunks",
                input={"raw_document_id": doc.id, "chunks": len(chunks)},
                output={"dim": dim, "model": settings.embedding_model, "duplicate_of": duplicate_of, "l4": l4_audit},
                latency_ms=embed_latency, status="ok",
            )
            ctx.step_no += 1
            article = self._new_article(
                doc, source, title, summary=analysis.summary.strip(), status="rejected", model_version=model_version, now=now
            )
            article.duplicate_of = duplicate_of
            article.summary_zh = summary_zh
            article.key_points = valid_points
            article.category = analysis.category
            article.tags = tags
            article.importance_score = _dec(analysis.importance_score)
            article.novelty_score = _dec(analysis.novelty_score)
            article.credibility_score = _dec(cred)
            article.final_score = _dec(score)
            article.prompt_version = PROMPT_VERSION
            db.add(article)
            db.commit()
            return {
                "raw_document_id": doc.id, "article_id": article.id, "status": "rejected", "stage": "l4_duplicate",
                "duplicate_of": duplicate_of, "final_score": score, **evidence_fields,
            }

        record_step(
            db, ctx.run_id, agent_name="analyst", tool_name="embed_chunks",
            input={"raw_document_id": doc.id, "chunks": len(chunks)},
            output={"dim": dim, "model": settings.embedding_model, "duplicate_of": None, "l4": l4_audit},
            latency_ms=embed_latency, status="ok",
        )
        ctx.step_no += 1

        # 5) 实体与关系（仅 final_score ≥ 60：entity_topic_extraction）
        #    放在写库之前：LLM 输出不合法时直接失败，不会留下半写入的文章（record_step 会 commit）
        extraction: ExtractionResult | None = None
        if decision.entity_topic_extraction:
            extract_user = (
                f"标题：{title}\n摘要：{analysis.summary}\n要点：{'; '.join(p['point'] for p in valid_points)}\n"
                f"正文：\n{body_for_llm}"
            )
            extraction, _ = self._llm_json(
                ctx, tier="medium", stage="extract", system=EXTRACT_SYSTEM, user=extract_user,
                schema_cls=ExtractionResult, max_tokens=3000,
                retry_hint="请压缩输出：entities 不超过 8 个、relations 不超过 5 个，确保 JSON 完整闭合。",
                trace_metadata={"raw_document_id": doc.id},
                trace_output_fn=lambda p: {
                    "entity_count": len(p.entities),
                    "relation_count": len(p.relations),
                    "entity_types": sorted({e.type for e in p.entities}),
                    "relation_predicates": sorted({r.predicate for r in p.relations})[:10],
                },
            )

        # 6) 写入 articles + article_chunks（含 tsv：jieba 分词）
        article = self._new_article(
            doc, source, title, summary=analysis.summary.strip(), status="analyzed", model_version=model_version, now=now
        )
        article.body_text = content if (source is not None and source.store_full_text) else None
        article.summary_zh = summary_zh
        article.key_points = valid_points
        article.category = analysis.category
        article.tags = tags
        article.importance_score = _dec(analysis.importance_score)
        article.novelty_score = _dec(analysis.novelty_score)
        article.credibility_score = _dec(cred)
        article.final_score = _dec(score)
        article.prompt_version = PROMPT_VERSION
        db.add(article)
        db.flush()
        for idx, (chunk_text_value, vec) in enumerate(zip(chunks, vectors, strict=True)):
            chunk = ArticleChunk(
                article_id=article.id,
                chunk_index=idx,
                content=chunk_text_value,
                token_count=max(1, len(chunk_text_value) // 4),
                embedding=vec,
                embedding_model=settings.embedding_model,
                tsv=None,
            )
            db.add(chunk)
            db.flush()
            tokens = tokenize_for_tsv(chunk_text_value)
            db.execute(
                text("UPDATE article_chunks SET tsv = to_tsvector('simple', :tok) WHERE id = :cid"),
                {"tok": tokens, "cid": chunk.id},
            )

        # 7) 实体与关系落库（抽取已在写库前完成）
        entity_count = relation_count = 0
        if extraction is not None:
            entity_count, relation_count = self._save_entities_and_relations(db, article, extraction, now)

        raw_meta = dict(doc.raw_meta or {})
        raw_meta["analysis"] = {
            "article_id": article.id,
            "decision": decision.action,
            "final_score": score,
            "evidence_total": len(analysis.key_points),
            "evidence_dropped": len(dropped_points),
            "chunks": len(chunks),
            "scoring_version": "scoring_v1",
            "prompt_version": PROMPT_VERSION,
        }
        doc.raw_meta = raw_meta
        db.commit()
        return {
            "raw_document_id": doc.id,
            "article_id": article.id,
            "status": "analyzed",
            "category": analysis.category,
            "final_score": score,
            "decision": decision.action,
            **evidence_fields,
            "chunks": len(chunks),
            "entities": entity_count,
            "relations": relation_count,
        }

    def _trace_evidence(self, ctx: AgentContext, outcome: dict[str, Any]) -> None:
        """T-10 证据片段校验 span（落库后带上 article_id）。"""
        if "evidence_total" not in outcome:
            return
        scope = current_scope()
        tracer = get_tracer(self.settings)
        if not scope or not scope.trace_id or not tracer.enabled:
            return
        dropped = int(outcome.get("evidence_dropped") or 0)
        tracer.span(
            scope.trace_id,
            "analyst.evidence_check",
            output={"passed": outcome.get("evidence_valid"), "dropped": dropped},
            metadata={
                "run_id": ctx.run_id,
                "article_id": outcome.get("article_id"),
                "raw_document_id": outcome.get("raw_document_id"),
                "total": outcome.get("evidence_total"),
                "passed": outcome.get("evidence_valid"),
                "dropped": dropped,
                "dropped_reasons": outcome.get("evidence_dropped_reasons") or [],
                "decision": outcome.get("decision"),
                "status": outcome.get("status"),
            },
            level="WARNING" if dropped else "DEFAULT",
        ).end()

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _new_article(
        doc: RawDocument, source: Source | None, title: str, *, summary: str, status: str,
        model_version: str | None, now: datetime,
    ) -> Article:
        raw_meta = doc.raw_meta or {}
        return Article(
            raw_document_id=doc.id,
            source_id=doc.source_id,
            url=doc.url,
            title=title[:500],
            author=raw_meta.get("author"),
            language=raw_meta.get("language") or (source.language if source else None),
            published_at=doc.published_at,
            summary=summary,
            status=status,
            model_version=model_version,
            analyzed_at=now,
        )

    def _find_vector_duplicate(self, db: Session, vectors: list[list[float]]) -> tuple[int | None, dict[str, Any]]:
        """L4：多 chunk 最大余弦相似度 ≥ 阈值判重（TD-D01），返回 (已存在文章 id, 审计信息)。

        逐 chunk 做最近邻检索（上限 `l4_max_chunks`），取所有 chunk 的最高相似度；
        相比只看首 chunk，长文/首段模板化时漏判明显减少。审计信息写入 agent_steps。
        """
        threshold = float(self.settings.l4_duplicate_threshold)
        candidates = [vec for vec in vectors if vec][: max(1, int(self.settings.l4_max_chunks))]
        audit: dict[str, Any] = {
            "strategy": "multi_chunk_max",
            "chunks_compared": len(candidates),
            "threshold": threshold,
            "best_similarity": None,
            "best_chunk_index": None,
            "matched": False,
        }
        if not candidates:
            return None, audit
        best: tuple[int, float, int] | None = None
        for index, vec in enumerate(candidates):
            row = db.execute(
                text(
                    "SELECT article_id, 1 - (embedding <=> CAST(:v AS vector)) AS sim "
                    "FROM article_chunks "
                    "WHERE embedding IS NOT NULL AND (embedding_model = :m OR embedding_model IS NULL) "
                    "ORDER BY embedding <=> CAST(:v AS vector) LIMIT 1"
                ),
                {"v": _vec_literal(vec), "m": self.settings.embedding_model},
            ).first()
            if row is None:
                continue
            similarity = float(row.sim)
            if best is None or similarity > best[1]:
                best = (int(row.article_id), similarity, index)
        if best is None:
            return None, audit
        audit.update(
            {
                "best_similarity": round(best[1], 4),
                "best_chunk_index": best[2],
                "matched": best[1] >= threshold,
            }
        )
        return (best[0] if audit["matched"] else None), audit

    def _resolve_entity(
        self, db: Session, name: str, canonical_name: str, entity_type: str, now: datetime
    ) -> Entity:
        name = (name or "").strip()[:200]
        canonical = (canonical_name or name).strip()[:200]
        entity = db.scalar(
            select(Entity).where(Entity.entity_type == entity_type, Entity.canonical_name == canonical)
        )
        if entity is None and name:
            entity = db.scalar(
                select(Entity).where(Entity.entity_type == entity_type, Entity.aliases.contains([name]))
            )
        if entity is None:
            entity = Entity(
                name=name or canonical,
                canonical_name=canonical,
                entity_type=entity_type,
                aliases=[name] if name and name != canonical else [],
                external_ids={},
                mention_count=0,
                first_seen_at=now,
                last_seen_at=now,
            )
            db.add(entity)
            db.flush()
        else:
            aliases = list(entity.aliases or [])
            if name and name != entity.canonical_name and name not in aliases:
                aliases.append(name)
                entity.aliases = aliases
        entity.mention_count = int(entity.mention_count or 0) + 1
        entity.first_seen_at = entity.first_seen_at or now
        entity.last_seen_at = now
        return entity

    def _save_entities_and_relations(
        self, db: Session, article: Article, extraction: ExtractionResult, now: datetime
    ) -> tuple[int, int]:
        lookup: dict[str, Entity] = {}
        entity_count = 0
        for item in extraction.entities:
            entity = self._resolve_entity(db, item.name, item.canonical_name, item.type, now)
            lookup[entity.canonical_name.lower()] = entity
            lookup[item.name.lower()] = entity
            link = db.get(ArticleEntity, (article.id, entity.id))
            if link is None:
                db.add(
                    ArticleEntity(
                        article_id=article.id,
                        entity_id=entity.id,
                        role=item.role,
                        mention_count=item.mention_count,
                        confidence=_dec(item.confidence, 3),
                    )
                )
                entity_count += 1
            else:
                link.mention_count = int(link.mention_count or 0) + item.mention_count

        relation_count = 0
        for rel in extraction.relations:
            subject = lookup.get(rel.subject.strip().lower()) or db.scalar(
                select(Entity).where(Entity.canonical_name == rel.subject.strip())
            )
            obj = lookup.get(rel.object.strip().lower()) or db.scalar(
                select(Entity).where(Entity.canonical_name == rel.object.strip())
            )
            if subject is None or obj is None or subject.id == obj.id:
                continue
            predicate = "_".join(rel.predicate.strip().lower().replace("-", " ").split())[:40] or "other"
            exists = db.scalar(
                select(EntityRelation.id).where(
                    EntityRelation.subject_id == subject.id,
                    EntityRelation.predicate == predicate,
                    EntityRelation.object_id == obj.id,
                    EntityRelation.article_id == article.id,
                )
            )
            if exists is None:
                db.add(
                    EntityRelation(
                        subject_id=subject.id,
                        predicate=predicate,
                        object_id=obj.id,
                        article_id=article.id,
                        confidence=_dec(rel.confidence, 3),
                        valid_from=article.published_at or now,
                    )
                )
                relation_count += 1
        return entity_count, relation_count
