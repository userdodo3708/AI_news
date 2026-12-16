"""Orchestrator 输出 schema 与计划 DAG 校验（DEVELOPMENT_PLAN §6.2.1）。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

AgentName = Literal["collector", "analyst", "knowledge", "trend", "report", "reviewer"]
Intent = Literal["collect", "analyze", "knowledge", "trend", "report", "qa", "track", "composite"]


class PlanNode(BaseModel):
    id: str = Field(min_length=1, max_length=32)
    agent: AgentName
    action: str = Field(min_length=1, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    nodes: list[PlanNode] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_dag(self) -> Plan:
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("plan 节点 id 重复")
        known = set(ids)
        for n in self.nodes:
            if n.id in n.depends_on:
                raise ValueError(f"节点 {n.id} 不能依赖自己")
            unknown = [d for d in n.depends_on if d not in known]
            if unknown:
                raise ValueError(f"节点 {n.id} 依赖不存在的节点: {unknown}")
        # Kahn 拓扑排序检测环
        indeg = {n.id: len(n.depends_on) for n in self.nodes}
        children: dict[str, list[str]] = {n.id: [] for n in self.nodes}
        for n in self.nodes:
            for d in n.depends_on:
                children[d].append(n.id)
        queue = [i for i, deg in indeg.items() if deg == 0]
        visited = 0
        while queue:
            cur = queue.pop()
            visited += 1
            for ch in children[cur]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    queue.append(ch)
        if visited != len(self.nodes):
            raise ValueError("plan 存在循环依赖")
        return self


class OrchestratorOutput(BaseModel):
    intent: Intent
    plan: Plan
    token_budget: int = Field(default=60_000, ge=1_000, le=2_000_000)
    max_steps: int = Field(default=60, ge=1, le=1000)
    requires_human_review: bool = False
