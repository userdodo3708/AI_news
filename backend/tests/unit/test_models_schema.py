"""校验 SQLAlchemy 模型与 schema.sql 的表集合及评审增补列保持一致（不需要数据库）。"""

import re
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db import models  # noqa: F401  确保模型已注册到 metadata
from app.db.base import Base

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_SQL = (ROOT / "schema.sql").read_text(encoding="utf-8")


def _schema_tables() -> set[str]:
    return set(re.findall(r"CREATE TABLE\s+(\w+)\s*\(", SCHEMA_SQL))


def test_all_schema_tables_have_models():
    assert set(Base.metadata.tables) == _schema_tables()
    assert len(Base.metadata.tables) == 27


def test_models_compile_for_postgresql():
    dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert f"CREATE TABLE {table.name}" in ddl


def test_vector_dimension_is_1024():
    for table_name, column_name in [
        ("article_chunks", "embedding"),
        ("entities", "embedding"),
        ("topics", "embedding"),
        ("knowledge_items", "embedding"),
        ("events", "centroid"),
    ]:
        col = Base.metadata.tables[table_name].c[column_name]
        assert col.type.get_col_spec() == "vector(1024)"


def test_reviewed_schema_additions_present():
    t = Base.metadata.tables
    # S1
    assert "source_id" in t["subscriptions"].c
    # S2
    assert "verification_status" in t["events"].c
    # S3
    assert "heat_formula_version" in t["topic_metrics_daily"].c
    assert "heat_formula_version" in t["entity_metrics_daily"].c
    assert "detector_version" in t["trend_signals"].c
    # S4
    assert "source_count" in t["entity_metrics_daily"].c
    assert "discussion_count" in t["entity_metrics_daily"].c
    # S5
    assert "max_steps" in t["agent_runs"].c
    # S6
    assert "prompt_version" in t["articles"].c
    assert "embedding_model" in t["article_chunks"].c
    # S9
    assert "password_hash" in t["users"].c
    assert "is_active" in t["users"].c
    # S10
    for name in ("channel", "status", "error", "attempt_count"):
        assert name in t["notifications"].c


def test_schema_sql_contains_same_additions():
    for needle in [
        "verification_status",
        "heat_formula_version",
        "detector_version",
        "max_steps",
        "prompt_version",
        "embedding_model",
        "password_hash",
        "attempt_count",
        "source_id      bigint REFERENCES sources(id)",
    ]:
        assert needle in SCHEMA_SQL, f"schema.sql 缺少 {needle}"
