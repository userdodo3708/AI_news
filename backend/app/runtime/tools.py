"""工具注册表与权限控制。

- 每个工具声明允许调用的 Agent 白名单（Runtime 不信任模型输出的工具名）
- 只读工具可自动重试，写工具（write=True）不自动重试
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from app.runtime.context import AgentContext
from app.runtime.errors import AgentError, ToolNotFoundError, ToolPermissionError


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]
    allowed_agents: frozenset[str] = field(default_factory=frozenset)
    write: bool = False

    def schema(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}

    def openai_schema(self) -> dict[str, Any]:
        return {"type": "function", "function": self.schema()}


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: Callable[..., Any],
        *,
        allowed_agents: Iterable[str],
        write: bool = False,
    ) -> ToolSpec:
        if name in self._tools:
            raise ValueError(f"tool already registered: {name}")
        spec = ToolSpec(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler,
            allowed_agents=frozenset(allowed_agents),
            write=write,
        )
        self._tools[name] = spec
        return spec

    def get(self, name: str, agent_name: str) -> ToolSpec:
        spec = self._tools.get(name)
        if spec is None:
            raise ToolNotFoundError(f"未注册的工具: {name}")
        if agent_name not in spec.allowed_agents:
            raise ToolPermissionError(f"agent {agent_name!r} 无权调用工具 {name!r}")
        return spec

    def names(self, agent_name: str) -> list[str]:
        return [n for n, s in self._tools.items() if agent_name in s.allowed_agents]

    def openai_schemas(self, agent_name: str) -> list[dict[str, Any]]:
        return [s.openai_schema() for s in self._tools.values() if agent_name in s.allowed_agents]


# ---------------------------------------------------------------- 内置只读工具
def _tool_get_sources(ctx: AgentContext, tier: int | None = None) -> list[dict[str, Any]]:
    """查询启用中的信源（只读）。"""
    if ctx.db is None:
        raise AgentError("数据库会话不可用")
    from app.db.models import Source

    stmt = select(Source).where(Source.enabled.is_(True)).order_by(Source.id)
    if tier is not None:
        stmt = stmt.where(Source.credibility_tier == int(tier))
    return [
        {
            "id": s.id,
            "seed_key": (s.config or {}).get("seed_key"),
            "name": s.name,
            "credibility_tier": s.credibility_tier,
            "fetch_method": s.fetch_method,
            "fetch_interval_minutes": s.fetch_interval_minutes,
            "source_type": s.source_type,
        }
        for s in ctx.db.scalars(stmt).all()
    ]


def _tool_get_recent_stats(ctx: AgentContext, days: int = 7) -> dict[str, Any]:
    """查询最近 N 天的采集与文章统计（只读）。"""
    if ctx.db is None:
        raise AgentError("数据库会话不可用")
    from app.db.models import Article, CrawlRun, RawDocument

    since = datetime.now(UTC) - timedelta(days=int(days))
    return {
        "days": int(days),
        "raw_documents": int(ctx.db.scalar(select(func.count(RawDocument.id)).where(RawDocument.fetched_at >= since)) or 0),
        "articles": int(ctx.db.scalar(select(func.count(Article.id)).where(Article.created_at >= since)) or 0),
        "crawl_runs": int(ctx.db.scalar(select(func.count(CrawlRun.id)).where(CrawlRun.started_at >= since)) or 0),
    }


def default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        "get_sources",
        "查询当前启用中的信源列表，可按可信度等级过滤",
        {"type": "object", "properties": {"tier": {"type": "integer", "minimum": 1, "maximum": 4}}, "required": []},
        _tool_get_sources,
        allowed_agents=["orchestrator"],
    )
    registry.register(
        "get_recent_stats",
        "查询最近 N 天的采集与文章数量统计",
        {"type": "object", "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 90}}, "required": []},
        _tool_get_recent_stats,
        allowed_agents=["orchestrator"],
    )
    return registry
