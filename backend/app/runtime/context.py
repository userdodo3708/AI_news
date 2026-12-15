"""Agent 执行上下文。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session


@dataclass
class AgentContext:
    """单个节点 / 单次 Agent 运行的上下文。

    - step_no / tokens_used 在 Runtime 内累计（有 run_id 时同时落库 agent_steps / agent_runs）
    - max_steps 与 token_budget 由任务级预算下发，Runtime 强制执行
    """

    agent_name: str
    goal: str
    run_id: int | None = None
    node_id: str = ""
    token_budget: int = 60_000
    max_steps: int = 12
    params: dict[str, Any] = field(default_factory=dict)
    upstream: dict[str, Any] = field(default_factory=dict)
    db: Session | None = None
    step_no: int = 0
    tokens_used: int = 0
    cost_usd: float = 0.0
