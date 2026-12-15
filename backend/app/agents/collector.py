"""Collector Agent：按信源执行抓取（不调用 LLM），每个信源记录一条 agent_steps。"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.ratelimit import DomainRateLimiter
from app.collectors.service import collect_source
from app.core.config import Settings, get_settings
from app.db.models import Source
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError, AgentNotImplementedError
from app.runtime.recorder import record_step


class CollectorAgent:
    name = "collector"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client_factory: Callable[[], httpx.Client] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client_factory = client_factory

    def _select_sources(self, db: Session, params: dict[str, Any]) -> list[Source]:
        source_ids = params.get("source_ids")
        stmt = select(Source).order_by(Source.id)
        if source_ids:
            stmt = stmt.where(Source.id.in_([int(i) for i in source_ids]))
        else:
            stmt = stmt.where(Source.enabled.is_(True))
        sources = list(db.scalars(stmt).all())
        keys = params.get("source_keys") or params.get("sources")
        if keys:
            wanted = set(keys)
            sources = [s for s in sources if (s.config or {}).get("seed_key") in wanted or s.name in wanted]
        return sources

    def run(self, ctx: AgentContext, action: str = "collect", **_: Any) -> dict[str, Any]:
        if action != "collect":
            raise AgentNotImplementedError(f"collector 不支持动作 {action!r}")
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        params = ctx.params or {}
        sources = self._select_sources(ctx.db, params)
        max_items = params.get("max_items_per_source")
        crawl_run_ids: list[int] = []
        new_document_ids: list[int] = []
        duplicates = 0
        failures: list[dict[str, Any]] = []

        for source in sources:
            started = time.perf_counter()
            client = self.client_factory() if self.client_factory else None
            limiter = DomainRateLimiter(0.0 if self.client_factory else self.settings.default_request_interval_seconds)
            seed_key = (source.config or {}).get("seed_key")
            try:
                outcome = collect_source(
                    ctx.db,
                    source,
                    agent_run_id=ctx.run_id,
                    settings=self.settings,
                    client=client,
                    limiter=limiter,
                    max_items=max_items,
                )
            except Exception as exc:  # noqa: BLE001  单信源异常不影响其他信源
                record_step(
                    ctx.db,
                    ctx.run_id,
                    agent_name="collector",
                    tool_name="collect_source",
                    input={"source_id": source.id, "source_key": seed_key},
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                    latency_ms=int((time.perf_counter() - started) * 1000),
                )
                ctx.step_no += 1
                failures.append({"source_id": source.id, "source_key": seed_key, "error": str(exc)})
                continue
            finally:
                if client is not None:
                    client.close()

            ok = outcome.status == "success"
            record_step(
                ctx.db,
                ctx.run_id,
                agent_name="collector",
                tool_name="collect_source",
                input={"source_id": source.id, "source_key": seed_key, "max_items_per_source": max_items},
                output={
                    "crawl_run_id": outcome.crawl_run_id,
                    "status": outcome.status,
                    "items_found": outcome.items_found,
                    "items_new": outcome.items_new,
                    "duplicates": outcome.duplicates,
                    "note": outcome.error if ok else None,
                },
                latency_ms=int((time.perf_counter() - started) * 1000),
                status="ok" if ok else "error",
                error=None if ok else outcome.error,
            )
            ctx.step_no += 1
            crawl_run_ids.append(outcome.crawl_run_id)
            new_document_ids.extend(outcome.new_document_ids)
            duplicates += outcome.duplicates
            if not ok:
                failures.append({"source_id": source.id, "source_key": seed_key, "error": outcome.error})

        return {
            "sources_processed": len(sources),
            "crawl_run_ids": crawl_run_ids,
            "new_document_ids": new_document_ids,
            "new_documents": len(new_document_ids),
            "duplicates_skipped": duplicates,
            "failures": failures,
        }
