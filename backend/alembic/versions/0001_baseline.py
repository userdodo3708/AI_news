"""baseline: 项目根目录 schema.sql（27 张表 + pgvector/pg_trgm + 索引 + 评审增补 S1~S10）

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-14

说明：
- 基线直接执行 `schema.sql`，保证与项目建表脚本逐字一致（表、约束、索引、HNSW 向量索引、触发器无关）。
- 后续结构变更新增版本文件（alembic revision），不再修改本文件。
- 已经用 `scripts/init_db.py` 初始化的库请执行 `alembic stamp head` 标记为基线，而不是重新 upgrade。
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 仓库布局：backend/alembic/versions/0001_baseline.py → parents[3] = 项目根目录
# 容器布局：/srv/backend/alembic/versions/0001_baseline.py → parents[3] = /srv（schema.sql 复制在 /srv/schema.sql）
SCHEMA_SQL = Path(__file__).resolve().parents[3] / "schema.sql"

TABLES = [
    "users",
    "sources",
    "crawl_runs",
    "raw_documents",
    "events",
    "articles",
    "article_chunks",
    "entities",
    "article_entities",
    "entity_relations",
    "topics",
    "article_topics",
    "external_signals",
    "topic_metrics_daily",
    "entity_metrics_daily",
    "trend_signals",
    "knowledge_items",
    "knowledge_citations",
    "reports",
    "report_citations",
    "subscriptions",
    "notifications",
    "agent_runs",
    "agent_steps",
    "reviews",
    "eval_cases",
    "eval_results",
]


def _statements(sql_text: str) -> list[str]:
    """去掉 `--` 行注释后按分号切分为单条语句（schema.sql 的字符串字面量中不含分号与 `--`）。"""
    cleaned_lines = []
    for line in sql_text.splitlines():
        idx = line.find("--")
        cleaned_lines.append(line[:idx] if idx >= 0 else line)
    return [stmt.strip() for stmt in "\n".join(cleaned_lines).split(";") if stmt.strip()]


def upgrade() -> None:
    if not SCHEMA_SQL.exists():
        raise FileNotFoundError(f"schema.sql not found: {SCHEMA_SQL}")
    for stmt in _statements(SCHEMA_SQL.read_text(encoding="utf-8")):
        op.execute(stmt)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
    op.execute("DROP EXTENSION IF EXISTS vector")
