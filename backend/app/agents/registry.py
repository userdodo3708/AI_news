"""Agent 注册表：按名称分发到具体实现；尚未实现的 Agent 用占位实现显式报错。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from app.agents.analyst import AnalystAgent
from app.agents.collector import CollectorAgent
from app.agents.knowledge import KnowledgeAgent
from app.agents.orchestrator import OrchestratorAgent
from app.agents.report import ReportAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.trend import TrendAgent
from app.core.config import Settings, get_settings
from app.core.llm import LLMClient
from app.runtime.context import AgentContext
from app.runtime.errors import AgentNotImplementedError


class PendingAgent:
    """尚未实现的 Agent：被调用时抛出 AgentNotImplementedError，让运行以明确原因失败。"""

    def __init__(self, name: str) -> None:
        self.name = name

    def run(self, ctx: AgentContext, action: str | None = None, **_: Any) -> dict[str, Any]:
        raise AgentNotImplementedError(f"agent {self.name!r} 动作 {action!r} 尚未实现（一期后续里程碑）")


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, Any] = {}

    def register(self, name: str, agent: Any) -> None:
        self._agents[name] = agent

    def get(self, name: str) -> Any:
        return self._agents[name]

    def names(self) -> list[str]:
        return sorted(self._agents)


def default_agent_registry(
    *,
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    client_factory: Callable[[], httpx.Client] | None = None,
    embeddings: Any = None,
    analyst_content_loader: Callable[[Any], str] | None = None,
) -> AgentRegistry:
    settings = settings or get_settings()
    registry = AgentRegistry()
    registry.register("orchestrator", OrchestratorAgent(settings=settings, llm=llm))
    registry.register("collector", CollectorAgent(settings=settings, client_factory=client_factory))
    registry.register(
        "analyst",
        AnalystAgent(
            settings=settings,
            llm=llm or LLMClient(settings),
            embeddings=embeddings,
            content_loader=analyst_content_loader,
        ),
    )
    registry.register(
        "report",
        ReportAgent(settings=settings, llm=llm or LLMClient(settings), embeddings=embeddings),
    )
    registry.register("reviewer", ReviewerAgent(settings=settings, llm=llm or LLMClient(settings)))
    registry.register("knowledge", KnowledgeAgent(settings=settings, llm=llm or LLMClient(settings)))
    registry.register("trend", TrendAgent(settings=settings, llm=llm or LLMClient(settings)))
    return registry
