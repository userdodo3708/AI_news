"""知识层 Celery 任务（knowledge 队列）：文章入库后的事件聚类与知识沉淀。"""

from __future__ import annotations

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
