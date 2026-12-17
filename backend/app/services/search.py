"""混合检索与带引用问答（DEVELOPMENT_PLAN §6.5 / §7.2）。

- 关键词：article_chunks.tsv + plainto_tsquery('simple', jieba tokens)
- 语义：article_chunks.embedding <=> query vector（pgvector）
- 融合：RRF（k=60），取 top_k
- 问答：强模型基于检索片段作答，输出 [n] 引用；无证据时明确拒答
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.embeddings import EmbeddingClient, EmbeddingError
from app.core.llm import LLMClient, LLMError
from app.core.observability import current_scope, get_tracer
from app.pipeline.tokenizer import tokenize_for_tsv

logger = logging.getLogger(__name__)

RRF_K = 60
DEFAULT_CANDIDATE_K = 30
DEFAULT_TOP_K = 8
SNIPPET_CHARS = 320
NO_EVIDENCE_ANSWER = "知识库中没有足够信息。"

_CITATION_RE = re.compile(r"\[(\d+)\]")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in", "is", "it",
    "of", "on", "or", "that", "the", "this", "to", "was", "were", "what", "when", "where",
    "which", "who", "why", "with", "about", "does", "do", "did", "has", "have", "had",
    "的", "了", "是", "在", "和", "与", "及", "或", "一个", "哪些", "什么", "如何", "怎么",
}


def build_tsquery(text_value: str) -> str:
    """把自然语言查询转为 to_tsquery 的 OR 表达式（过滤停用词与标点）。

    question 类查询若用 plainto_tsquery 的 AND 语义，常因 what/is/the 等停用词导致 0 命中；
    这里保留实词并用 OR 提升召回，排序仍由 ts_rank 决定。
    """
    tokens: list[str] = []
    for token in tokenize_for_tsv(text_value).split():
        token = token.strip().lower()
        if not token or token in _STOPWORDS:
            continue
        if not _TOKEN_RE.fullmatch(token):
            continue
        if len(token) == 1 and not ("\u4e00" <= token <= "\u9fff"):
            continue
        if token not in tokens:
            tokens.append(token)
    return " | ".join(tokens)


class SearchError(RuntimeError):
    pass


@dataclass(frozen=True)
class SearchFilters:
    category: str | None = None
    source_id: int | None = None
    topic_id: int | None = None
    entity_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    min_score: float | None = None


def extract_citation_refs(text_value: str) -> list[int]:
    """提取文本中的 [n] 引用编号（去重升序）。"""
    return sorted({int(m.group(1)) for m in _CITATION_RE.finditer(text_value or "")})


def rrf_fuse(
    keyword_rows: Iterable[dict[str, Any]],
    vector_rows: Iterable[dict[str, Any]],
    *,
    limit: int = DEFAULT_TOP_K,
    k: int = RRF_K,
) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion：score = Σ 1/(k + rank)，rank 从 1 开始。"""
    scores: dict[int, float] = {}
    merged: dict[int, dict[str, Any]] = {}
    keyword: dict[int, int] = {}
    vector: dict[int, int] = {}

    for rank, row in enumerate(keyword_rows, start=1):
        cid = int(row["chunk_id"])
        merged.setdefault(cid, dict(row))
        keyword[cid] = rank
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)

    for rank, row in enumerate(vector_rows, start=1):
        cid = int(row["chunk_id"])
        base = merged.setdefault(cid, dict(row))
        base["vector_similarity"] = row.get("similarity")
        vector[cid] = rank
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)

    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)[: max(1, limit)]
    out: list[dict[str, Any]] = []
    for cid in ordered:
        item = merged[cid]
        item["chunk_id"] = cid
        item["rrf_score"] = round(scores[cid], 6)
        item["keyword_rank"] = keyword.get(cid)
        item["vector_rank"] = vector.get(cid)
        item["vector_similarity"] = (
            round(float(item["vector_similarity"]), 4) if item.get("vector_similarity") is not None else None
        )
        item["snippet"] = _snippet(item.get("content") or "")
        item.pop("content", None)
        out.append(item)
    return out


def dedupe_by_article(results: Iterable[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    """同一文章只保留最高分片段，避免 TopK 被同一篇的多个 chunk 占满。"""
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for item in results:
        article_id = int(item["article_id"])
        if article_id in seen:
            continue
        seen.add(article_id)
        out.append(item)
        if len(out) >= max(1, limit):
            break
    return out


def _snippet(content: str, max_chars: int = SNIPPET_CHARS) -> str:
    content = " ".join((content or "").split())
    if len(content) <= max_chars:
        return content
    return content[:max_chars].rstrip() + "…"


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


def _filter_sql(filters: SearchFilters | None, params: dict[str, Any]) -> str:
    clauses = ["a.status IN ('analyzed','reviewed')", "a.duplicate_of IS NULL"]
    if filters is None:
        return " AND ".join(clauses)
    if filters.category:
        clauses.append("a.category = :category")
        params["category"] = filters.category
    if filters.source_id:
        clauses.append("a.source_id = :source_id")
        params["source_id"] = filters.source_id
    if filters.min_score is not None:
        clauses.append("a.final_score >= :min_score")
        params["min_score"] = float(filters.min_score)
    if filters.date_from:
        clauses.append("date(a.published_at) >= :date_from")
        params["date_from"] = filters.date_from
    if filters.date_to:
        clauses.append("date(a.published_at) <= :date_to")
        params["date_to"] = filters.date_to
    if filters.topic_id:
        clauses.append(
            "EXISTS (SELECT 1 FROM article_topics at WHERE at.article_id = a.id AND at.topic_id = :topic_id)"
        )
        params["topic_id"] = filters.topic_id
    if filters.entity_id:
        clauses.append(
            "EXISTS (SELECT 1 FROM article_entities ae WHERE ae.article_id = a.id AND ae.entity_id = :entity_id)"
        )
        params["entity_id"] = filters.entity_id
    return " AND ".join(clauses)


_BASE_SELECT = """
SELECT c.id AS chunk_id, c.article_id, c.content,
       a.title, a.url, a.category, a.final_score, a.published_at,
       s.name AS source_name, s.credibility_tier
"""
_BASE_FROM = """
FROM article_chunks c
JOIN articles a ON a.id = c.article_id
JOIN sources s ON s.id = a.source_id
"""


def hybrid_search(
    db: Session,
    settings: Settings,
    query: str,
    *,
    filters: SearchFilters | None = None,
    top_k: int = DEFAULT_TOP_K,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    embeddings: Any = None,
) -> dict[str, Any]:
    """执行关键词 + 向量混合检索，返回 {query, results, keyword_candidates, vector_candidates, vector_ok}。"""
    query = (query or "").strip()
    if not query:
        raise SearchError("查询不能为空")
    top_k = max(1, min(int(top_k), 50))
    candidate_k = max(top_k, min(int(candidate_k), 100))

    # T-19 检索 span（/qa 内嵌于运行 trace；/search 独立请求自建 trace 并立即 flush）
    scope = current_scope()
    tracer = get_tracer(settings)
    standalone = not (scope and scope.trace_id)
    trace_id = scope.trace_id if scope and scope.trace_id else tracer.trace_id(f"ai-radar:search:{uuid.uuid4().hex}")
    search_span = tracer.span(
        trace_id,
        "search.hybrid",
        input={"query": query[:200], "top_k": top_k, "candidate_k": candidate_k},
        metadata={
            "run_id": scope.run_id if scope else None,
            "agent_name": scope.agent if scope else None,
            "strategy": "keyword_tsquery_or + vector_hnsw + RRF(k=60)",
            "top_k": top_k,
            "filters": {k: v for k, v in (filters.__dict__.items() if filters else []) if v is not None},
        },
    )

    params: dict[str, Any] = {"limit": candidate_k}
    where = _filter_sql(filters, params)

    keyword_rows: list[dict[str, Any]] = []
    tsquery = build_tsquery(query)
    if tsquery:
        keyword_rows = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    f"{_BASE_SELECT}{_BASE_FROM} WHERE {where} AND c.tsv IS NOT NULL "
                    "AND c.tsv @@ to_tsquery('simple', :q) "
                    "ORDER BY ts_rank(c.tsv, to_tsquery('simple', :q)) DESC LIMIT :limit"
                ),
                {**params, "q": tsquery},
            ).all()
        ]

    vector_rows: list[dict[str, Any]] = []
    vector_ok = False
    try:
        embedder = embeddings or EmbeddingClient(settings)
        vector = embedder.embed_query(query)
        vector_rows = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    f"{_BASE_SELECT}, 1 - (c.embedding <=> CAST(:vec AS vector)) AS similarity"
                    f"{_BASE_FROM} WHERE {where} AND c.embedding IS NOT NULL "
                    "AND (c.embedding_model = :model OR c.embedding_model IS NULL) "
                    "ORDER BY c.embedding <=> CAST(:vec AS vector) LIMIT :limit"
                ),
                {**params, "model": settings.embedding_model, "vec": _vec_literal(vector)},
            ).all()
        ]
        vector_ok = True
    except EmbeddingError as exc:
        logger.warning("向量检索失败，降级为关键词检索: %s", exc)

    fused = rrf_fuse(keyword_rows, vector_rows, limit=max(top_k * 3, top_k)) if (keyword_rows or vector_rows) else []
    results = dedupe_by_article(fused, limit=top_k)
    if tracer.enabled:
        top_preview = [
            {
                "article_id": int(r.get("article_id")) if r.get("article_id") is not None else None,
                "chunk_id": int(r.get("chunk_id")) if r.get("chunk_id") is not None else None,
                "rrf_score": round(float(r.get("rrf_score") or 0), 5),
            }
            for r in results[:10]
        ]
        search_span.update(
            output={
                "results": len(results), "keyword_candidates": len(keyword_rows),
                "vector_candidates": len(vector_rows), "top_results": top_preview,
            },
            metadata={"vector_ok": vector_ok, "keyword_candidates": len(keyword_rows), "vector_candidates": len(vector_rows)},
        ).end()
        if standalone:
            tracer.flush()
    return {
        "query": query,
        "results": results,
        "keyword_candidates": len(keyword_rows),
        "vector_candidates": len(vector_rows),
        "vector_ok": vector_ok,
    }


QA_SYSTEM = """你是 AI Radar 知识库问答助手。只能依据给定的检索片段回答，不得引入片段之外的事实。
要求：
1. 用中文回答；先给结论，再给必要说明，控制在 200 字以内。
2. 每一句事实性结论后必须标注来源编号，如 [1]、[2][3]。
3. 只能使用片段列表中存在的编号；不要编造编号、链接、数字或日期。
4. 如果片段不足以回答，只输出：知识库中没有足够信息。
5. 不要输出 Markdown 标题。"""


def _build_context(results: list[dict[str, Any]]) -> tuple[str, dict[int, dict[str, Any]]]:
    lines: list[str] = []
    citations: dict[int, dict[str, Any]] = {}
    for idx, item in enumerate(results, start=1):
        published = item.get("published_at")
        if isinstance(published, (datetime, date)):
            published = published.date().isoformat() if isinstance(published, datetime) else published.isoformat()
        else:
            published = str(published) if published else "未知"
        lines.append(
            f"[{idx}] 标题：{item.get('title')}｜来源：{item.get('source_name')}（T{item.get('credibility_tier')}）"
            f"｜日期：{published}\n{item.get('snippet')}"
        )
        citations[idx] = {
            "ref_no": idx,
            "article_id": int(item["article_id"]),
            "chunk_id": int(item["chunk_id"]),
            "title": item.get("title"),
            "url": item.get("url"),
            "source_name": item.get("source_name"),
            "published_at": published,
            "snippet": item.get("snippet"),
            "rrf_score": item.get("rrf_score"),
        }
    return "\n\n".join(lines), citations


def answer_question(
    db: Session,
    settings: Settings,
    llm: LLMClient,
    question: str,
    *,
    filters: SearchFilters | None = None,
    top_k: int = DEFAULT_TOP_K,
    embeddings: Any = None,
) -> dict[str, Any]:
    """检索 + 强模型回答，返回回答、引用列表与检索元数据。"""
    question = (question or "").strip()
    if not question:
        raise SearchError("问题不能为空")
    search = hybrid_search(
        db, settings, question, filters=filters, top_k=top_k, embeddings=embeddings
    )
    results = search["results"]
    scope = current_scope()
    tracer = get_tracer(settings)
    trace_id = scope.trace_id if scope and scope.trace_id else None

    def _trace_response(
        answer_text: str, used_citations: list[dict[str, Any]], *, tokens_in: int, tokens_out: int,
        model: str | None, refusal: bool,
    ) -> None:
        if not tracer.enabled or not trace_id:
            return
        tracer.span(
            trace_id,
            "qa.response",
            input={"question": question[:300], "top_k": top_k},
            output={
                "answer_preview": (answer_text or "")[:500],
                "citation_article_ids": [c.get("article_id") for c in used_citations],
                "citations": len(used_citations),
            },
            metadata={
                "run_id": scope.run_id if scope else None,
                "retrieved": len(results),
                "vector_ok": search["vector_ok"],
                "citation_ids": [c.get("article_id") for c in used_citations],
                "refusal": refusal,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "model": model,
                "prompt_version": "qa.v1",
            },
        ).end()

    if not results:
        _trace_response(NO_EVIDENCE_ANSWER, [], tokens_in=0, tokens_out=0, model=None, refusal=True)
        return {
            "answer": NO_EVIDENCE_ANSWER,
            "citations": [],
            "retrieved": 0,
            "vector_ok": search["vector_ok"],
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "model": None,
        }
    if not llm.available("strong"):
        raise SearchError("未配置可用的强模型（LLM_STRONG_*），无法进行问答")

    context, citations = _build_context(results)
    messages = [
        {"role": "system", "content": QA_SYSTEM},
        {"role": "user", "content": f"问题：{question}\n\n检索片段：\n{context}"},
    ]
    try:
        resp = llm.chat("strong", messages, max_tokens=1200, temperature=0.2)
    except LLMError as exc:
        raise SearchError(f"问答模型调用失败: {exc}") from exc

    answer = (resp.text or "").strip() or NO_EVIDENCE_ANSWER
    used = [n for n in extract_citation_refs(answer) if n in citations]
    invalid = [n for n in extract_citation_refs(answer) if n not in citations]
    if invalid:
        # 去掉越界引用，避免对外输出悬空编号
        for n in invalid:
            answer = answer.replace(f"[{n}]", "")
        answer = answer.strip()
    used_citations = [citations[n] for n in used]
    model_name = resp.model or settings.llm("strong").model
    _trace_response(
        answer, used_citations, tokens_in=resp.tokens_in, tokens_out=resp.tokens_out,
        model=model_name, refusal=answer == NO_EVIDENCE_ANSWER,
    )
    return {
        "answer": answer,
        "citations": used_citations,
        "retrieved": len(results),
        "vector_ok": search["vector_ok"],
        "tokens_in": resp.tokens_in,
        "tokens_out": resp.tokens_out,
        "cost_usd": float(getattr(resp, "cost_usd", 0.0) or 0.0),
        "model": model_name,
    }
