"""知识层 Celery 任务（knowledge 队列）：文章入库后的事件聚类与知识沉淀。"""

from __future__ import annotations

from typing import Any

from app.agents.orchestrator import build_reconcile_goal
from app.workers.celery_app import celery_app
from app.workers.tasks.common import execute_goal


@celery_app.task(name="app.workers.tasks.knowledge.ingest_pending", bind=True, max_retries=1)
def ingest_pending(self, limit: int | None = None) -> dict:
    goal = f"知识入库：事件聚类与知识沉淀，最多 {int(limit or 30)} 条"
    return execute_goal(goal)


@celery_app.task(name="app.workers.tasks.knowledge.reconcile", bind=True, max_retries=1)
def reconcile(self) -> dict:
    return execute_goal("知识条目过期检查与实体归一")


@celery_app.task(name="app.workers.tasks.knowledge.discover_topics", bind=True, max_retries=1)
def discover_topics(self) -> dict:
    return execute_goal("话题聚类：按文章内容发现候选主题与新兴话题")


@celery_app.task(name="app.workers.tasks.knowledge.reconcile_targets", bind=True, max_retries=1)
def reconcile_targets(
    self,
    article_ids: list[int] | None = None,
    entity_ids: list[int] | None = None,
    topic_ids: list[int] | None = None,
) -> dict:
    """订阅命中触发的轻量定向知识复核（TD-D24）：经 Orchestrator → LangGraph → Knowledge Agent 执行。"""
    goal = build_reconcile_goal(article_ids or [], entity_ids or [], topic_ids or [])
    if not goal:
        return {"status": "skipped", "reason": "no_targets"}
    return execute_goal(goal, trigger_type="subscription")


def enqueue_targeted_reconcile(payload: dict[str, Any]) -> dict[str, Any]:
    """由订阅匹配回调调用：投递定向复核任务到 knowledge 队列（幂等由通知去重保证）。"""
    article_ids = [int(value) for value in (payload.get("article_ids") or [])]
    entity_ids = [int(value) for value in (payload.get("entity_ids") or [])]
    topic_ids = [int(value) for value in (payload.get("topic_ids") or [])]
    goal = build_reconcile_goal(article_ids, entity_ids, topic_ids)
    if not goal:
        return {"queued": False, "reason": "no_targets"}
    async_result = reconcile_targets.delay(article_ids, entity_ids, topic_ids)
    return {"queued": True, "task_id": str(getattr(async_result, "id", "") or "")}
