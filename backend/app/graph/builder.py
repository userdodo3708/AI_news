"""LangGraph 图构建：plan → execute(循环直到 DAG 完成) → human_review(interrupt) → finalize。

- LangGraph 负责节点间状态流转、检查点与人工中断；节点内部由各 Agent（Agent Loop / Collector）执行
- execute 节点每次挑出「依赖已满足」的计划节点，可并行的节点用线程池并行执行
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy.orm import sessionmaker

from app.agents.orchestrator import AGENT_MAX_STEPS
from app.agents.registry import AgentRegistry
from app.core.config import Settings
from app.core.observability import get_tracer, trace_scope
from app.db.models import AgentRun
from app.db.session import SessionLocal
from app.graph.state import RadarState
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError
from app.runtime.recorder import record_step

logger = logging.getLogger(__name__)


class RunCancelledError(AgentError):
    """任务已被取消。"""


def _now() -> datetime:
    return datetime.now(UTC)


def _merge_outputs(outputs: dict[str, Any]) -> dict[str, Any]:
    return dict(outputs or {})


def make_plan_node(
    registry: AgentRegistry, settings: Settings, session_factory: sessionmaker = SessionLocal
) -> Callable[[RadarState], dict]:
    def plan_node(state: RadarState) -> dict:
        run_id = state["run_id"]
        with session_factory() as db:
            run = db.get(AgentRun, run_id)
            if run is None:
                return {"errors": [f"agent_run {run_id} 不存在"], "status": "failed"}
            if run.status == "cancelled":
                return {"errors": ["任务已取消"], "status": "failed"}
            run.status = "running"
            run.started_at = run.started_at or _now()
            db.commit()
            ctx = AgentContext(
                agent_name="orchestrator",
                goal=state["goal"],
                run_id=run_id,
                token_budget=int(run.token_budget or settings.default_token_budget),
                max_steps=AGENT_MAX_STEPS["orchestrator"],
                db=db,
            )
            tracer = get_tracer(settings)
            trace_id = run.langfuse_trace_id
            plan_obs = tracer.span(
                trace_id,
                "orchestrator.plan",
                input={"goal": (state.get("goal") or "")[:300]},
                metadata={"run_id": run_id, "agent_name": "orchestrator"},
            )
            try:
                with trace_scope(trace_id, run_id=run_id, agent="orchestrator", stage="plan"):
                    output = registry.get("orchestrator").plan(ctx)
            except Exception as exc:  # noqa: BLE001
                msg = f"plan 失败: {type(exc).__name__}: {exc}"
                plan_obs.update(level="ERROR", status_message=msg[:400], output={"error": msg[:500]}).end()
                record_step(db, run_id, agent_name="orchestrator", status="error", error=msg)
                run.status, run.error, run.finished_at = "failed", msg[:2000], _now()
                db.commit()
                return {"errors": [msg], "status": "failed"}

            if ctx.step_no == 0:  # 模板路径未经过 LLM，补记一条规划步骤
                record_step(
                    db,
                    run_id,
                    agent_name="orchestrator",
                    input={"goal": state["goal"]},
                    output={
                        "intent": output.intent,
                        "template": True,
                        "nodes": [f"{n.id}:{n.agent}.{n.action}" for n in output.plan.nodes],
                    },
                )
            plan_nodes = output.plan.model_dump(mode="json")["nodes"]
            run.plan = {
                "intent": output.intent,
                "nodes": plan_nodes,
                "token_budget": output.token_budget,
                "max_steps": output.max_steps,
                "requires_human_review": output.requires_human_review,
            }
            # 任务级预算：用户可在创建任务时收紧，但不能放宽模板上限
            planned_budget = int(output.token_budget)
            if run.token_budget:
                planned_budget = min(planned_budget, int(run.token_budget))
            else:
                planned_budget = min(planned_budget, settings.default_token_budget * 3)
            planned_steps = int(output.max_steps)
            if run.max_steps:
                planned_steps = min(planned_steps, int(run.max_steps))
            run.token_budget = planned_budget
            run.max_steps = planned_steps
            db.commit()
            # T-02 Orchestrator 规划 span
            plan_obs.update(
                output={
                    "intent": output.intent,
                    "nodes": [f"{n.id}:{n.agent}.{n.action}" for n in output.plan.nodes],
                    "requires_human_review": bool(output.requires_human_review),
                },
                metadata={
                    "run_id": run_id,
                    "agent_name": "orchestrator",
                    "intent": output.intent,
                    "template": ctx.step_no == 0,
                    "node_count": len(plan_nodes),
                    "token_budget": planned_budget,
                    "max_steps": planned_steps,
                    "requires_human_review": bool(output.requires_human_review),
                },
            ).end()
            return {
                "intent": output.intent,
                "plan": {"nodes": plan_nodes},
                "token_budget": planned_budget,
                "max_steps": planned_steps,
                "requires_human_review": bool(output.requires_human_review),
                "completed_nodes": [],
                "node_outputs": {},
                "errors": [],
                "human_decision": None,
                "tokens_used": int(run.tokens_used or 0),
                "status": "running",
            }

    return plan_node


def make_execute_node(
    registry: AgentRegistry, settings: Settings, session_factory: sessionmaker = SessionLocal
) -> Callable[[RadarState], dict]:
    def execute_node(state: RadarState) -> dict:
        if state.get("errors"):
            return {}
        run_id = state["run_id"]
        plan_nodes: list[dict[str, Any]] = (state.get("plan") or {}).get("nodes") or []
        completed = list(state.get("completed_nodes") or [])
        outputs = _merge_outputs(state.get("node_outputs") or {})
        pending = [n for n in plan_nodes if n["id"] not in completed]
        ready = [n for n in pending if all(dep in completed for dep in n.get("depends_on", []))]
        if not ready:
            return {"errors": [f"计划无法继续：存在未满足依赖的节点 {[n['id'] for n in pending]}"]}

        def run_one(node: dict[str, Any]) -> tuple[str, dict[str, Any] | None, str | None]:
            with session_factory() as db:
                run = db.get(AgentRun, run_id)
                if run is None:
                    return node["id"], None, "agent_run 不存在"
                if run.status == "cancelled":
                    return node["id"], None, "任务已取消"
                remaining = int(run.token_budget or settings.default_token_budget) - int(run.tokens_used or 0)
                if remaining <= 0:
                    get_tracer(settings).event(
                        run.langfuse_trace_id,
                        "runtime.budget_exhausted",
                        metadata={
                            "run_id": run_id, "node_id": node["id"],
                            "tokens_used": int(run.tokens_used or 0), "token_budget": run.token_budget,
                        },
                    )
                    return node["id"], None, f"BudgetExceeded: 任务 token 预算耗尽（已用 {run.tokens_used}）"
                agent_name = node["agent"]
                agent = registry.get(agent_name)
                ctx = AgentContext(
                    agent_name=agent_name,
                    goal=state["goal"],
                    run_id=run_id,
                    node_id=node["id"],
                    token_budget=remaining,
                    max_steps=int(AGENT_MAX_STEPS.get(agent_name, settings.worker_max_steps)),
                    params=dict(node.get("params") or {}),
                    upstream={dep: outputs.get(dep) for dep in node.get("depends_on", [])},
                    db=db,
                )
                try:
                    with trace_scope(
                        run.langfuse_trace_id,
                        run_id=run_id,
                        agent=agent_name,
                        metadata={"node_id": node["id"]},
                    ):
                        result = agent.run(ctx, action=node.get("action"))
                    return node["id"], result, None
                except Exception as exc:  # noqa: BLE001
                    get_tracer(settings).event(
                        run.langfuse_trace_id,
                        "runtime.node_failed",
                        metadata={
                            "run_id": run_id, "node_id": node["id"], "agent_name": agent_name,
                            "error": f"{type(exc).__name__}: {exc}"[:300],
                        },
                        level="ERROR",
                    )
                    return node["id"], None, f"{type(exc).__name__}: {exc}"

        results: list[tuple[str, dict[str, Any] | None, str | None]]
        if len(ready) == 1:
            results = [run_one(ready[0])]
        else:
            with ThreadPoolExecutor(max_workers=min(4, len(ready))) as pool:
                results = list(pool.map(run_one, ready))

        errors = list(state.get("errors") or [])
        for node_id, result, err in results:
            if err:
                errors.append(f"节点 {node_id}: {err}")
            else:
                outputs[node_id] = result or {}
                completed.append(node_id)

        with session_factory() as db:
            run = db.get(AgentRun, run_id)
            tokens_used = int(run.tokens_used or 0) if run else int(state.get("tokens_used") or 0)
            cancelled = bool(run and run.status == "cancelled")
        if cancelled and not errors:
            errors.append("任务已取消")
        return {
            "node_outputs": outputs,
            "completed_nodes": completed,
            "errors": errors,
            "tokens_used": tokens_used,
        }

    return execute_node


def route_after_execute(state: RadarState) -> str:
    if state.get("errors"):
        return "finalize"
    plan_nodes = (state.get("plan") or {}).get("nodes") or []
    completed = set(state.get("completed_nodes") or [])
    if any(n["id"] not in completed for n in plan_nodes):
        return "execute"
    if state.get("requires_human_review") and not state.get("human_decision"):
        return "review"
    return "finalize"


def human_review_node(state: RadarState) -> dict:
    """人工抽检中断点：interrupt() 挂起图并持久化检查点，resume 后返回审核决定。"""
    decision = interrupt(
        {
            "type": "human_review",
            "run_id": state.get("run_id"),
            "intent": state.get("intent"),
            "completed_nodes": state.get("completed_nodes") or [],
            "summary": {
                k: {kk: vv for kk, vv in (v or {}).items() if kk in ("sources_processed", "new_documents", "duplicates_skipped")}
                for k, v in (state.get("node_outputs") or {}).items()
            },
        }
    )
    if isinstance(decision, dict):
        decision = decision.get("decision") or decision.get("resume") or "approve"
    return {"human_decision": str(decision or "approve")}


def make_finalize_node(settings: Settings, session_factory: sessionmaker = SessionLocal) -> Callable[[RadarState], dict]:
    def finalize_node(state: RadarState) -> dict:
        run_id = state["run_id"]
        errors = state.get("errors") or []
        decision = state.get("human_decision")
        with session_factory() as db:
            run = db.get(AgentRun, run_id)
            if run is None:
                return {"status": "failed"}
            if run.status == "cancelled":
                return {"status": "cancelled"}
            if errors:
                run.status, run.error = "failed", "; ".join(errors)[:2000]
            elif decision in ("reject", "rejected", "驳回"):
                run.status, run.error = "failed", "人工审核驳回"
            else:
                run.status, run.error = "succeeded", None
            run.finished_at = _now()
            run.checkpoint = {
                "thread_id": str(run_id),
                "status": run.status,
                "completed_nodes": state.get("completed_nodes") or [],
                "human_decision": decision,
                "tokens_used": int(run.tokens_used or 0),
                "updated_at": run.finished_at.isoformat(),
            }
            db.commit()
            return {"status": run.status}

    return finalize_node


def build_graph(
    *,
    registry: AgentRegistry,
    settings: Settings,
    checkpointer: Any = None,
    session_factory: sessionmaker = SessionLocal,
):
    graph = StateGraph(RadarState)
    graph.add_node("plan", make_plan_node(registry, settings, session_factory))
    graph.add_node("execute", make_execute_node(registry, settings, session_factory))
    graph.add_node("human_review", human_review_node)
    graph.add_node("finalize", make_finalize_node(settings, session_factory))
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "execute")
    graph.add_conditional_edges(
        "execute",
        route_after_execute,
        {"execute": "execute", "review": "human_review", "finalize": "finalize"},
    )
    graph.add_edge("human_review", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
