"""LangGraph 状态定义（节点间共享的唯一流转状态；节点内部的推理消息不进入此状态）。"""

from __future__ import annotations

from typing import Any, TypedDict


class RadarState(TypedDict, total=False):
    run_id: int
    goal: str
    trigger_type: str
    user_id: int | None

    # plan 节点产出
    intent: str
    plan: dict[str, Any]  # {"nodes": [{id, agent, action, params, depends_on}]}
    token_budget: int
    max_steps: int
    requires_human_review: bool

    # execute 节点累积
    completed_nodes: list[str]
    node_outputs: dict[str, Any]
    errors: list[str]
    tokens_used: int

    # human_review 节点
    human_decision: str | None

    # 终态：running / waiting_review / succeeded / failed / cancelled
    status: str
