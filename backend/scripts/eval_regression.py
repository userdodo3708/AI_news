"""评估集 v1 / 检索回归脚本（DEVELOPMENT_PLAN §12.1、§13）。

一期先覆盖「检索召回」：以已分析文章标题为查询，期望命中该文章（Recall@K）。
- `--seed`：从现有文章生成 `eval_cases`（task_type='qa'，input_ref.query=标题）
- 默认执行所有 retrieval 用例，写 `eval_results`，输出 Recall@K 与逐条结果
- Embedding 不可用时自动降级为关键词检索，并在 model_version 标注 keyword_only

用法（backend 目录）：
    .venv/Scripts/python.exe scripts/eval_regression.py --seed --limit 20 \
        --database-url postgresql+psycopg://airadar@localhost:5432/airadar
    .venv/Scripts/python.exe scripts/eval_regression.py --top-k 5
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from statistics import mean

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI Radar 检索评估回归")
    parser.add_argument("--seed", action="store_true", help="从已分析文章生成评测用例")
    parser.add_argument("--limit", type=int, default=20, help="最多评测条数")
    parser.add_argument("--top-k", type=int, default=5, help="Recall@K")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    return parser.parse_args()


def main() -> int:
    args = _args()
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from sqlalchemy import select

    from app.core.config import Settings
    from app.db.models import Article, EvalCase, EvalResult
    from app.db.session import SessionLocal
    from app.services.search import SearchError, SearchFilters, hybrid_search

    settings = Settings()
    top_k = max(1, min(args.top_k, 20))

    with SessionLocal() as db:
        if args.seed:
            articles = db.scalars(
                select(Article)
                .where(Article.status.in_(("analyzed", "reviewed")), Article.duplicate_of.is_(None))
                .order_by(Article.final_score.desc())
                .limit(max(1, args.limit))
            ).all()
            existing = {
                (case.input_ref or {}).get("query")
                for case in db.scalars(select(EvalCase).where(EvalCase.task_type == "qa")).all()
            }
            created = 0
            for article in articles:
                query = article.title[:200]
                if query in existing:
                    continue
                db.add(
                    EvalCase(
                        task_type="qa",
                        input_ref={"query": query, "filters": {"source_id": article.source_id}},
                        expected={"article_ids": [article.id]},
                        notes="检索召回自评：标题应命中原文",
                    )
                )
                created += 1
            db.commit()
            print(f"已生成 {created} 条检索评测用例（跳过 {len(articles) - created} 条已存在）")

        cases = db.scalars(
            select(EvalCase).where(EvalCase.task_type == "qa").order_by(EvalCase.id).limit(max(1, args.limit))
        ).all()
        rows: list[dict] = []
        for case in cases:
            query = str((case.input_ref or {}).get("query") or "")
            expected = [int(x) for x in ((case.expected or {}).get("article_ids") or [])]
            filters = (case.input_ref or {}).get("filters") or {}
            try:
                result = hybrid_search(
                    db,
                    settings,
                    query,
                    filters=SearchFilters(
                        source_id=filters.get("source_id"),
                        category=filters.get("category"),
                        min_score=filters.get("min_score"),
                    ),
                    top_k=top_k,
                )
                hits = [int(item["article_id"]) for item in result["results"]]
                vector_ok = result["vector_ok"]
            except SearchError as exc:
                rows.append({"case_id": case.id, "query": query[:80], "score": 0.0, "error": str(exc)})
                continue
            score = 1.0 if any(aid in hits for aid in expected) else 0.0
            rows.append(
                {
                    "case_id": case.id,
                    "query": query[:80],
                    "expected": expected,
                    "hits": hits[:top_k],
                    "score": score,
                    "vector_ok": vector_ok,
                }
            )
            db.add(
                EvalResult(
                    eval_case_id=case.id,
                    model_version=settings.embedding_model if vector_ok else "keyword_only",
                    prompt_version=None,
                    actual={"hits": hits, "vector_ok": vector_ok},
                    score=score,
                )
            )
        db.commit()

    recall = mean([r["score"] for r in rows]) if rows else 0.0
    summary = {"cases": len(rows), "top_k": top_k, "recall_at_k": round(recall, 4), "rows": rows}
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"评测 {len(rows)} 条，Recall@{top_k} = {recall:.2%}")
        for row in rows:
            print(f"- case {row['case_id']} score={row['score']:.0f} query={row['query']!r} hits={row.get('hits')}")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
