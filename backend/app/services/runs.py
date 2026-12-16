"""Agent 运行服务：创建任务、执行/恢复 LangGraph、入队（Celery）、打包结果。"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
from langgraph.types import Command
from sqlalchemy.orm import Session

from app.agents.registry import AgentRegistry, default_agent_registry
from app.core.config import Settings, get_settings
from app.core.llm import LLMClient
from app.core.observability import get_tracer, trace_id_for_run, trace_scope
from app.db.models import AgentRun, AgentStep
from app.db.session import SessionLocal
from app.graph.builder import build_graph
from app.graph.checkpointer import open_checkpointer

logger = logging.getLogger(__name__)


def create_run(
    db: Session,
    *,
    goal: str,
    trigger_type: str = "user",
    user_id: int | None = None,
    token_budget: int | None = None,
    max_steps: int | None = None,
    settings: Settings | None = None,
) -> AgentRun:
    settings = settings or get_settings()
    run = AgentRun(
        user_id=user_id,
        trigger_type=trigger_type,
        goal=goal,
        status="queued",
        token_budget=token_budget or settings.default_token_budget,
        max_steps=max_steps,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def submit_run(run_id: int) -> bool:
    """将任务投递到 Celery orchestration 队列；投递失败时保持 queued 并返回 False。"""
    try:
        from app.workers.tasks.orchestration import execute_agent_run

        execute_agent_run.delay(run_id)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("任务 %s 入队失败（可稍后 resume）: %s", run_id, exc)
        return False


def submit_resume(run_id: int, decision: str = "approve") -> bool:
    try:
        from app.workers.tasks.orchestration import resume_agent_run

        resume_agent_run.delay(run_id, decision)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("任务 %s 恢复入队失败: %s", run_id, exc)
        return False


def _interrupt_payload(state: dict[str, Any]) -> Any:
    interrupts = state.get("__interrupt__")
    if not interrupts:
        return None
    out = []
    for item in interrupts:
        value = getattr(item, "value", item)
        out.append(value)
    return out


def _run_graph(
    graph: Any,
    run_id: int,
    goal: str,
    *,
    thread_id: str | None = None,
    resume: Any = None,
    settings: Settings | None = None,
) -> str:
    settings = settings or get_settings()
    tracer = get_tracer(settings)
    config = {"configurable": {"thread_id": thread_id or str(run_id)}, "recursion_limit": 80}
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} 不存在")
        trace_id = run.langfuse_trace_id or trace_id_for_run(run_id, settings)
        if run.langfuse_trace_id != trace_id:
            run.langfuse_trace_id = trace_id
            db.commit()
        root_meta = {
            "run_id": run_id,
            "trigger_type": run.trigger_type,
            "goal": (goal or "")[:300],
            "token_budget": run.token_budget,
            "max_steps": run.max_steps,
            "thread_id": config["configurable"]["thread_id"],
            "resumed": resume is not None,
            "user_id": run.user_id,
        }
    # T-01 运行根 trace（名称在拿到 intent 后更新为 run:{run_id}:{intent}）
    root = tracer.span(trace_id, f"run:{run_id}:pending", input={"goal": (goal or "")[:300]}, metadata=root_meta)
    try:
        with trace_scope(trace_id, run_id=run_id, agent="orchestrator"):
            if resume is not None:
                state = graph.invoke(Command(resume=resume), config=config)
            else:
                state = graph.invoke({"run_id": run_id, "goal": goal}, config=config)
    except Exception as exc:  # noqa: BLE001  意外异常也要结束根 trace 并刷新
        root.update(
            level="ERROR", status_message=f"{type(exc).__name__}: {exc}"[:400],
            output={"status": "failed", "error": str(exc)[:500]},
        ).end()
        tracer.flush()
        raise
    if state is None:
        state = {}
    interrupted = bool(state.get("__interrupt__"))
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        if run is None:
            root.end()
            tracer.flush()
            return "missing"
        now = datetime.now(UTC)
        if interrupted:
            if run.status != "cancelled":
                run.status = "waiting_review"
                run.checkpoint = {
                    "thread_id": config["configurable"]["thread_id"],
                    "status": "waiting_review",
                    "completed_nodes": state.get("completed_nodes") or [],
                    "interrupt": _interrupt_payload(state),
                    "tokens_used": int(run.tokens_used or 0),
                    "updated_at": now.isoformat(),
                }
                db.commit()
            # T-05 人工抽检中断事件
            tracer.event(
                trace_id,
                "runtime.human_review_interrupt",
                metadata={"run_id": run_id, "completed_nodes": state.get("completed_nodes") or [], "interrupt_type": "human_review"},
            )
            intent = state.get("intent") or (run.plan or {}).get("intent") or "unknown"
            root.update(
                name=f"run:{run_id}:{intent}",
                output={
                    "status": run.status, "intent": intent,
                    "completed_nodes": state.get("completed_nodes") or [], "tokens_used": run.tokens_used,
                },
                metadata={
                    **root_meta, "intent": intent, "status": run.status,
                    "tokens_used": int(run.tokens_used or 0), "cost_usd": float(run.cost_usd or 0),
                },
            ).end()
            tracer.flush()
            return run.status
        if run.status == "running":  # 兜底：正常情况下 finalize 节点已写入终态
            run.status = "failed" if state.get("errors") else "succeeded"
            run.error = "; ".join(state.get("errors") or [])[:2000] or None
            run.finished_at = now
            db.commit()
        intent = state.get("intent") or (run.plan or {}).get("intent") or "unknown"
        final_status = run.status
        failed = final_status in ("failed", "cancelled")
        root.update(
            name=f"run:{run_id}:{intent}",
            output={
                "status": final_status,
                "intent": intent,
                "completed_nodes": state.get("completed_nodes") or [],
                "tokens_used": int(run.tokens_used or 0),
                "cost_usd": float(run.cost_usd or 0),
                "error": (run.error or "")[:500] or None,
            },
            metadata={
                **root_meta,
                "intent": intent,
                "status": final_status,
                "tokens_used": int(run.tokens_used or 0),
                "cost_usd": float(run.cost_usd or 0),
                "error": (run.error or "")[:300] or None,
            },
            level="ERROR" if failed else "DEFAULT",
            status_message=(run.error or None) if failed else None,
        ).end()
        tracer.flush()
        return final_status


def _resolve_registry(
    settings: Settings,
    registry: AgentRegistry | None,
    llm: LLMClient | None,
    client_factory: Callable[[], httpx.Client] | None,
) -> AgentRegistry:
    if registry is not None:
        return registry
    return default_agent_registry(settings=settings, llm=llm or LLMClient(settings), client_factory=client_factory)


def execute_run(
    run_id: int,
    *,
    settings: Settings | None = None,
    registry: AgentRegistry | None = None,
    llm: LLMClient | None = None,
    client_factory: Callable[[], httpx.Client] | None = None,
    checkpointer: Any = None,
) -> str:
    """执行一个已创建的任务（从 queued 经 LangGraph 到终态或 waiting_review）。"""
    settings = settings or get_settings()
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} 不存在")
        if run.status == "cancelled":
            return "cancelled"
        goal = run.goal
    agent_registry = _resolve_registry(settings, registry, llm, client_factory)
    if checkpointer is not None:
        graph = build_graph(registry=agent_registry, settings=settings, checkpointer=checkpointer)
        return _run_graph(graph, run_id, goal, settings=settings)
    with open_checkpointer(settings) as cp:
        graph = build_graph(registry=agent_registry, settings=settings, checkpointer=cp)
        return _run_graph(graph, run_id, goal, settings=settings)


def resume_run(
    run_id: int,
    *,
    decision: str = "approve",
    settings: Settings | None = None,
    registry: AgentRegistry | None = None,
    llm: LLMClient | None = None,
    client_factory: Callable[[], httpx.Client] | None = None,
    checkpointer: Any = None,
) -> str:
    """恢复任务：waiting_review → 以人工决定继续；failed → 以新线程重新执行。"""
    settings = settings or get_settings()
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} 不存在")
        status = run.status
        goal = run.goal
        if status not in ("waiting_review", "failed"):
            raise ValueError(f"当前状态不可恢复: {status}")
        if status == "failed":
            run.status = "running"
            run.error = None
            db.commit()

    agent_registry = _resolve_registry(settings, registry, llm, client_factory)

    def _go(cp: Any) -> str:
        graph = build_graph(registry=agent_registry, settings=settings, checkpointer=cp)
        if status == "waiting_review":
            return _run_graph(graph, run_id, goal, resume={"decision": decision}, settings=settings)
        new_thread = f"{run_id}:retry:{int(time.time())}"
        return _run_graph(graph, run_id, goal, thread_id=new_thread, settings=settings)

    if checkpointer is not None:
        return _go(checkpointer)
    with open_checkpointer(settings) as cp:
        return _go(cp)


def cancel_run(db: Session, run: AgentRun) -> AgentRun:
    if run.status in ("queued", "running", "waiting_review"):
        run.status = "cancelled"
        run.finished_at = datetime.now(UTC)
        run.error = "用户取消"
        db.commit()
        db.refresh(run)
    return run


# ---------------------------------------------------------------- 序列化
def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def run_to_dict(run: AgentRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "user_id": run.user_id,
        "trigger_type": run.trigger_type,
        "goal": run.goal,
        "status": run.status,
        "plan": run.plan,
        "checkpoint": run.checkpoint,
        "token_budget": run.token_budget,
        "max_steps": run.max_steps,
        "tokens_used": run.tokens_used,
        "cost_usd": float(run.cost_usd or 0),
        "langfuse_trace_id": run.langfuse_trace_id,
        "error": run.error,
        "started_at": _iso(run.started_at),
        "finished_at": _iso(run.finished_at),
        "created_at": _iso(run.created_at),
    }


def step_to_dict(step: AgentStep) -> dict[str, Any]:
    return {
        "id": step.id,
        "run_id": step.run_id,
        "step_no": step.step_no,
        "agent_name": step.agent_name,
        "tool_name": step.tool_name,
        "input": step.input,
        "output": step.output,
        "tokens_in": step.tokens_in,
        "tokens_out": step.tokens_out,
        "latency_ms": step.latency_ms,
        "status": step.status,
        "error": step.error,
        "created_at": _iso(step.created_at),
    }
