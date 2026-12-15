"""Analyst Agent 真实模型冒烟测试（LLM + Embedding + PostgreSQL + MinIO）。

对若干条尚未分析的 raw_documents 执行完整 Analyst 流水线（粗筛 → 分析/证据校验/评分 →
分块 → Embedding → L4 去重 → 实体关系），然后验证关键词与向量检索能否命中新文章。

用法（在 backend 目录，宿主机运行；.env 中 DATABASE_URL/S3_ENDPOINT_URL 是 compose 主机名，
需要用参数覆盖为 localhost）：
    .venv/Scripts/python.exe scripts/smoke_analyst.py --limit 3 \
        --database-url postgresql+psycopg://airadar@localhost:5432/airadar \
        --s3-endpoint http://localhost:9000
    .venv/Scripts/python.exe scripts/smoke_analyst.py --ids 165,166 --query "agent memory benchmark"
    .venv/Scripts/python.exe scripts/smoke_analyst.py --limit 3 --json

也可以在容器内运行（compose 环境无需覆盖地址）：
    docker compose -f deploy/docker-compose.yml exec api python scripts/smoke_analyst.py --limit 3

退出码：0 = 至少 1 篇入库且检索命中；1 = 流水线或检索验证失败。
注意：会真实消耗 LLM/Embedding 调用费用，且仅处理“尚无 articles 记录”的原始文档。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyst 流水线真实模型冒烟测试")
    parser.add_argument("--limit", type=int, default=3, help="分析文档数（建议 3~5，默认 3）")
    parser.add_argument("--ids", default="", help="逗号分隔的 raw_document id，指定后忽略 --limit/--source-ids")
    parser.add_argument("--source-ids", default="", help="逗号分隔的信源 id，只从这些信源挑选")
    parser.add_argument("--query", default="", help="检索验证查询语句，默认取第一篇入库文章标题")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL（如指向 localhost）")
    parser.add_argument("--s3-endpoint", default="", help="覆盖 S3_ENDPOINT_URL（如 http://localhost:9000）")
    parser.add_argument("--skip-retrieval", action="store_true", help="只跑分析，不验证检索")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    return parser.parse_args()


def _int_list(value: str) -> list[int]:
    return [int(x) for x in value.replace("，", ",").split(",") if x.strip()]


def _select_documents(db, *, ids: list[int], source_ids: list[int], limit: int):  # noqa: ANN001
    from sqlalchemy import select

    from app.db.models import Article, RawDocument

    if ids:
        stmt = select(RawDocument).where(RawDocument.id.in_(ids)).order_by(RawDocument.id)
        return list(db.scalars(stmt).all())

    stmt = (
        select(RawDocument)
        .outerjoin(Article, Article.raw_document_id == RawDocument.id)
        .where(Article.id.is_(None), RawDocument.snapshot_path.is_not(None))
    )
    if source_ids:
        stmt = stmt.where(RawDocument.source_id.in_(source_ids))
    stmt = stmt.order_by(RawDocument.fetched_at.desc(), RawDocument.id.desc()).limit(max(limit * 6, 12))

    # 优先覆盖不同信源，避免 3 篇都来自同一个 arXiv 分类
    picked: list = []
    seen_sources: set[int] = set()
    for doc in db.scalars(stmt).all():
        if doc.source_id not in seen_sources:
            picked.append(doc)
            seen_sources.add(doc.source_id)
        if len(picked) >= limit:
            return picked
    for doc in db.scalars(stmt).all():
        if doc not in picked:
            picked.append(doc)
        if len(picked) >= limit:
            break
    return picked[:limit]


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


def _verify_retrieval(db, settings, article_id: int, query: str) -> dict:  # noqa: ANN001
    from sqlalchemy import text

    from app.core.embeddings import EmbeddingClient
    from app.pipeline.tokenizer import tokenize_for_tsv

    tokens = tokenize_for_tsv(query)
    keyword_rows = db.execute(
        text(
            "SELECT c.article_id, a.title, ts_rank(c.tsv, plainto_tsquery('simple', :q)) AS score "
            "FROM article_chunks c JOIN articles a ON a.id = c.article_id "
            "WHERE c.tsv @@ plainto_tsquery('simple', :q) "
            "ORDER BY score DESC LIMIT 5"
        ),
        {"q": tokens or query},
    ).all()

    started = time.perf_counter()
    vector = EmbeddingClient(settings).embed_query(query)
    embed_ms = int((time.perf_counter() - started) * 1000)
    vector_rows = db.execute(
        text(
            "SELECT c.article_id, a.title, 1 - (c.embedding <=> CAST(:v AS vector)) AS score "
            "FROM article_chunks c JOIN articles a ON a.id = c.article_id "
            "WHERE c.embedding IS NOT NULL "
            "ORDER BY c.embedding <=> CAST(:v AS vector) LIMIT 5"
        ),
        {"v": _vec_literal(vector)},
    ).all()

    keyword_hit = any(int(r.article_id) == article_id for r in keyword_rows)
    vector_rank = next((i + 1 for i, r in enumerate(vector_rows) if int(r.article_id) == article_id), None)

    def _rows(rows) -> list[dict]:  # noqa: ANN001
        return [
            {"article_id": int(r.article_id), "title": (r.title or "")[:80], "score": round(float(r.score), 4)}
            for r in rows
        ]

    return {
        "query": query,
        "keyword_hit": keyword_hit,
        "vector_rank": vector_rank,
        "embedding_latency_ms": embed_ms,
        "keyword_top5": _rows(keyword_rows),
        "vector_top5": _rows(vector_rows),
        "pass": keyword_hit and vector_rank is not None,
    }


def main() -> int:
    args = _parse_args()
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url
    if args.s3_endpoint:
        os.environ["S3_ENDPOINT_URL"] = args.s3_endpoint

    from app.agents.analyst import AnalystAgent
    from app.core.config import Settings
    from app.core.llm import LLMClient
    from app.db.models import AgentRun, Article
    from app.db.session import SessionLocal
    from app.runtime.context import AgentContext
    from app.services.runs import create_run

    settings = Settings()
    ids, source_ids = _int_list(args.ids), _int_list(args.source_ids)
    limit = max(1, args.limit)

    with SessionLocal() as db:
        docs = _select_documents(db, ids=ids, source_ids=source_ids, limit=limit)
        if not docs:
            print("没有可分析的待处理文档（需要 raw_documents 尚无 articles 且含快照）。", file=sys.stderr)
            return 1
        doc_ids = [d.id for d in docs]
        print(f"待分析 {len(doc_ids)} 篇：{doc_ids}")
        run = create_run(db, goal=f"Analyst 真实模型冒烟：{len(doc_ids)} 篇", trigger_type="user", settings=settings)
        run.status = "running"
        db.commit()
        ctx = AgentContext(
            agent_name="analyst",
            goal="真实模型冒烟测试",
            run_id=run.id,
            token_budget=settings.default_token_budget,
            max_steps=120,
            params={"raw_document_ids": doc_ids, "limit": len(doc_ids)},
            db=db,
        )
        started = time.perf_counter()
        result = AnalystAgent(settings=settings, llm=LLMClient(settings)).run(ctx, action="analyze_batch")
        elapsed = round(time.perf_counter() - started, 1)
        run = db.get(AgentRun, run.id)
        run.status = "succeeded" if not result["failures"] else "failed"
        run.finished_at = datetime.now(UTC)
        if result["failures"]:
            run.error = json.dumps(result["failures"], ensure_ascii=False)[:2000]
        db.commit()
        run_id, tokens_used = run.id, int(run.tokens_used or 0)

        analyzed = [r for r in result["results"] if r.get("status") == "analyzed"]
        retrieval = None
        if analyzed and not args.skip_retrieval:
            first = db.get(Article, analyzed[0]["article_id"])
            query = args.query or (first.title[:120] if first else "")
            retrieval = _verify_retrieval(db, settings, int(first.id), query)

    summary = {
        "run_id": run_id,
        "elapsed_seconds": elapsed,
        "tokens_used": tokens_used,
        "documents_scanned": result["documents_scanned"],
        "analyzed": result["analyzed"],
        "rejected": result["rejected"],
        "l4_duplicates": result["l4_duplicates"],
        "failures": result["failures"],
        "results": result["results"],
        "retrieval": retrieval,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"\nrun {run_id} 用时 {elapsed}s，消耗 tokens {tokens_used}")
        for item in result["results"]:
            line = (
                f"- doc {item['raw_document_id']}: {item['status']} stage={item.get('stage', '-')}"
                f" article={item.get('article_id')} score={item.get('final_score', '-')}"
            )
            if item.get("chunks") is not None:
                line += f" chunks={item['chunks']} entities={item.get('entities')} relations={item.get('relations')}"
            if item.get("evidence_dropped"):
                line += f" dropped_evidence={item['evidence_dropped']}"
            print(line)
        if result["failures"]:
            print(f"\n失败：{result['failures']}")
        if retrieval:
            print(f"\n检索验证：{retrieval['query']!r}")
            print(
                f"- 关键词命中={retrieval['keyword_hit']} | 向量排名={retrieval['vector_rank']}"
                f"（{retrieval['embedding_latency_ms']}ms）"
            )
            print(f"- 向量 Top3: {retrieval['vector_top5'][:3]}")
            print(f"- 关键词 Top3: {retrieval['keyword_top5'][:3]}")
            print(f"- 结论：{'PASS' if retrieval['pass'] else 'FAIL'}")
    if result["failures"]:
        return 1
    if retrieval is not None and not retrieval["pass"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
