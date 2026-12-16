"""重建 Embedding 索引（TD-16 / DEVELOPMENT_PLAN §14.2）。

用途：更换 Embedding 模型、推理实现（如 Ollama → 本地 ONNX）或维度后，重算
`article_chunks.embedding` 并更新 `embedding_model`，保证查询向量与存量向量同源。

用法（backend 目录）：
    # 只重算模型标识不一致或为空的 chunk
    .venv/Scripts/python.exe scripts/reindex_embeddings.py \
        --database-url postgresql+psycopg://airadar@localhost:5432/airadar
    # 强制全量重算
    .venv/Scripts/python.exe scripts/reindex_embeddings.py --all --batch-size 8
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="重建 article_chunks Embedding")
    parser.add_argument("--all", action="store_true", help="强制重算全部 chunk（默认仅模型不一致/空向量）")
    parser.add_argument("--limit", type=int, default=0, help="最多处理条数（0=不限）")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--dry-run", action="store_true", help="只统计不写库")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    return parser.parse_args()


def main() -> int:
    args = _args()
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from sqlalchemy import func, or_, select

    from app.core.config import Settings
    from app.core.embeddings import EmbeddingClient, EmbeddingError
    from app.db.models import ArticleChunk
    from app.db.session import SessionLocal

    settings = Settings()
    target_model = settings.embedding_model
    with SessionLocal() as db:
        stmt = select(ArticleChunk).order_by(ArticleChunk.id)
        if not args.all:
            stmt = stmt.where(
                or_(
                    ArticleChunk.embedding.is_(None),
                    ArticleChunk.embedding_model.is_(None),
                    ArticleChunk.embedding_model != target_model,
                )
            )
        if args.limit > 0:
            stmt = stmt.limit(args.limit)
        chunks = db.scalars(stmt).all()
        total = db.scalar(select(func.count()).select_from(ArticleChunk)) or 0
        print(
            f"目标模型={target_model} provider={settings.embedding_provider} "
            f"待处理={len(chunks)} / 总 chunk={total}"
        )
        if args.dry_run or not chunks:
            return 0

        client = EmbeddingClient(settings)
        batch_size = max(1, args.batch_size)
        started = time.perf_counter()
        done = 0
        try:
            for start in range(0, len(chunks), batch_size):
                batch = chunks[start : start + batch_size]
                vectors = client.embed_texts([c.content for c in batch], batch_size=batch_size)
                if len(vectors) != len(batch):
                    raise EmbeddingError(f"向量数量不符：{len(vectors)} != {len(batch)}")
                for chunk, vector in zip(batch, vectors, strict=True):
                    chunk.embedding = vector
                    chunk.embedding_model = target_model
                db.commit()
                done += len(batch)
                print(f"  进度 {done}/{len(chunks)}")
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            print(f"重建失败：{type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        elapsed = time.perf_counter() - started
        print(f"完成 {done} 条，用时 {elapsed:.1f}s（{done / max(elapsed, 1e-6):.2f} chunk/s）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
