"""LangGraph 检查点存储：Postgres（持久化，跨进程恢复）或内存（仅测试）。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.core.config import Settings


def psycopg_dsn(database_url: str) -> str:
    """SQLAlchemy URL（postgresql+psycopg://...）→ libpq 连接串（postgresql://...）。"""
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


@contextmanager
def open_checkpointer(settings: Settings, *, dsn: str | None = None) -> Iterator[Any]:
    """打开检查点存储。postgres 模式下自动执行 saver.setup()（幂等建表）。"""
    if settings.checkpoint_backend == "memory":
        from langgraph.checkpoint.memory import InMemorySaver

        yield InMemorySaver()
        return
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(psycopg_dsn(dsn or settings.database_url)) as saver:
        saver.setup()
        yield saver
