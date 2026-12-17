"""Collector 核心服务：单信源抓取 → 合规检查 → 适配器解析 → 多级去重 → 落库 → 状态/失败计数/告警。

去重层级（DEVELOPMENT_PLAN §6.3）：
- L1 URL 规范化 + sha256：命中已存在记录则跳过（不入库）
- L2 内容哈希：命中则写入 raw_documents 并在 raw_meta.dedup 标记 duplicate（跳过后续分析，Q14）
- L3 SimHash：7 天窗口内海明距离 ≤ 阈值判近重复（同上标记）
- L4 向量相似度由后续 Analyst/Knowledge 阶段处理
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.adapters import (
    AdapterError,
    RawItem,
    SignalsOnlySource,
    fetch_github_api,
    fetch_html,
    fetch_playwright,
    fetch_rss,
)
from app.collectors.ratelimit import DomainRateLimiter
from app.collectors.robots import RobotsChecker
from app.core.config import Settings, get_settings
from app.core.observability import current_scope, get_tracer
from app.core.storage import upload_snapshot
from app.db.models import CrawlRun, RawDocument, Source
from app.pipeline.dedup import from_signed_64, hamming_distance, simhash64, to_signed_64
from app.pipeline.url import canonicalize_url, content_hash, url_hash
from app.services.alerts import send_alert

logger = logging.getLogger(__name__)


class RobotsDisallowedError(RuntimeError):
    """robots.txt 禁止抓取目标地址。"""


@dataclass
class CollectOutcome:
    crawl_run_id: int
    source_id: int
    status: str  # success / failed
    items_found: int = 0
    items_new: int = 0
    duplicates: int = 0
    error: str | None = None
    new_document_ids: list[int] = field(default_factory=list)


@dataclass
class _StoreResult:
    new_id: int | None
    duplicate: bool
    level: str | None = None
    duplicate_of: int | None = None


def clean_text(value: str | None) -> str | None:
    """移除 NUL 字符（PostgreSQL text/jsonb 不接受 \\u0000，部分网页正文会带控制字符）。"""
    if value is None:
        return None
    return value.replace("\x00", "")


def clean_json(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {str(k).replace("\x00", ""): clean_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_json(v) for v in value]
    return value


def _fetch_with_compliance(
    source: Source,
    *,
    client: httpx.Client,
    robots: RobotsChecker,
    limiter: DomainRateLimiter,
    settings: Settings,
    max_items: int | None,
) -> list[RawItem]:
    method = source.fetch_method
    cfg = source.config or {}
    if cfg.get("signals_only"):
        raise SignalsOnlySource("signals_only：仅作热度信号，不产生文章")
    if method == "github_api":
        # GitHub REST API 受 API 条款约束（使用官方 API + 可选 Token），不抓取被 robots 禁止的 atom
        return fetch_github_api(client, source, limiter, settings.github_token, max_items=max_items)

    target = source.homepage_url
    if method == "api":
        base = source.homepage_url if source.homepage_url.endswith("/") else source.homepage_url + "/"
        target = f"{base}topstories.json"
    allowed, note = robots.check(target)
    if not allowed:
        raise RobotsDisallowedError(f"robots.txt 禁止抓取: {target}（{note}）")

    if method == "rss":
        return fetch_rss(client, source, limiter, max_items=max_items)
    if method == "html":
        limit = max_items or settings.html_max_article_links
        return fetch_html(client, source, limiter, max_items=limit)
    if method == "api":
        raise AdapterError("api 适配器当前仅支持 signals_only 信源（Hacker News 热度信号）")
    if method == "playwright":
        limit = max_items or settings.html_max_article_links
        # 浏览器/依赖不可用时 fetch_playwright 内部降级为 HTTP 抓取并在 raw_meta 标记 fallback
        return fetch_playwright(client, source, limiter, max_items=limit)
    raise AdapterError(f"未知抓取方式: {method}")


def _store_item(
    db: Session, source: Source, crawl: CrawlRun, item: RawItem, settings: Settings, now: datetime
) -> _StoreResult:
    try:
        canonical = canonicalize_url(item.url)
    except ValueError:
        return _StoreResult(None, False)
    uhash = url_hash(canonical)
    if db.scalar(select(RawDocument.id).where(RawDocument.url_hash == uhash).limit(1)):
        return _StoreResult(None, True, "url_hash")  # L1：同一 URL 已存在，跳过

    content_text = clean_text(item.content) or ""
    chash = content_hash(content_text) if len(content_text) >= 50 else None
    window_start = now - timedelta(days=settings.simhash_window_days)
    dup_of: int | None = None
    dedup_level: str | None = None
    if chash:
        existing = db.scalar(
            select(RawDocument.id)
            .where(RawDocument.content_hash == chash, RawDocument.fetched_at >= window_start)
            .limit(1)
        )
        if existing:
            dup_of, dedup_level = int(existing), "content_hash"

    sim = simhash64(f"{item.title}\n{content_text}") if content_text else None
    if dup_of is None and sim is not None:
        recent = db.execute(
            select(RawDocument.id, RawDocument.simhash)
            .where(RawDocument.simhash.is_not(None), RawDocument.fetched_at >= window_start)
            .order_by(RawDocument.id.desc())
            .limit(2000)
        ).all()
        for row_id, other in recent:
            if hamming_distance(sim, from_signed_64(int(other))) <= settings.simhash_max_distance:
                dup_of, dedup_level = int(row_id), "simhash"
                break

    snapshot_path = None
    if dup_of is None and content_text:
        key = f"raw/{source.id}/{now:%Y/%m}/{uhash[:16]}.txt"
        snapshot_path = upload_snapshot(settings, key, content_text)

    raw_meta: dict[str, Any] = dict(item.raw_meta or {})
    raw_meta.update({"author": item.author, "language": source.language, "adapter": source.fetch_method})
    if dup_of is not None:
        raw_meta["dedup"] = {"level": dedup_level, "duplicate_of": dup_of}
    raw_meta = clean_json(raw_meta)
    doc = RawDocument(
        source_id=source.id,
        crawl_run_id=crawl.id,
        url=item.url,
        canonical_url=canonical,
        url_hash=uhash,
        content_hash=chash,
        simhash=to_signed_64(sim) if sim is not None else None,
        title=(clean_text(item.title) or "")[:500] or None,
        published_at=item.published_at,
        fetched_at=now,
        http_status=item.http_status,
        snapshot_path=snapshot_path,
        raw_meta=raw_meta,
    )
    db.add(doc)
    db.flush()
    if dup_of is not None:
        return _StoreResult(None, True, dedup_level, dup_of)
    return _StoreResult(doc.id, False)


def _mark_failure(
    db: Session,
    source: Source,
    crawl: CrawlRun,
    *,
    now: datetime,
    error: str,
    settings: Settings,
    status_label: str = "failed",
    disable_source: bool = False,
) -> None:
    crawl.status = "failed"
    crawl.finished_at = datetime.now(UTC)
    crawl.error = error[:2000]
    source.last_fetched_at = now
    source.last_status = status_label
    source.consecutive_failures = int(source.consecutive_failures or 0) + 1
    if disable_source:
        source.robots_allowed = False
        source.enabled = False
    elif source.consecutive_failures >= settings.source_max_consecutive_failures:
        source.enabled = False
    db.commit()
    if not source.enabled:
        send_alert(
            settings,
            "source_auto_disabled",
            {
                "source_id": source.id,
                "source_name": source.name,
                "consecutive_failures": source.consecutive_failures,
                "robots_allowed": source.robots_allowed,
                "last_error": error[:300],
            },
        )


def _collect_source_impl(
    db: Session,
    source: Source,
    *,
    agent_run_id: int | None = None,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
    robots: RobotsChecker | None = None,
    limiter: DomainRateLimiter | None = None,
    max_items: int | None = None,
    now: datetime | None = None,
) -> CollectOutcome:
    """抓取单个信源一次（实现），返回采集结果。所有状态（crawl_runs / sources / raw_documents）落库。"""
    settings = settings or get_settings()
    now = now or datetime.now(UTC)
    max_items = max_items if max_items is not None else settings.collector_max_items_per_source
    own_client = client is None
    if client is None:
        client = httpx.Client(timeout=30.0, headers={"User-Agent": settings.user_agent}, follow_redirects=True)
    limiter = limiter or DomainRateLimiter(settings.default_request_interval_seconds)
    robots = robots or RobotsChecker(client, settings.user_agent)

    crawl = CrawlRun(source_id=source.id, agent_run_id=agent_run_id, status="running", started_at=now)
    db.add(crawl)
    db.commit()
    db.refresh(crawl)
    outcome = CollectOutcome(crawl_run_id=crawl.id, source_id=source.id, status="failed")

    try:
        try:
            items = _fetch_with_compliance(
                source, client=client, robots=robots, limiter=limiter, settings=settings, max_items=max_items
            )
        except SignalsOnlySource as exc:
            crawl.status = "success"
            crawl.finished_at = datetime.now(UTC)
            crawl.error = str(exc)
            source.last_fetched_at = now
            source.last_status = "success"
            source.consecutive_failures = 0
            db.commit()
            outcome.status, outcome.error = "success", str(exc)
            return outcome
        except RobotsDisallowedError as exc:
            outcome.error = str(exc)
            _mark_failure(db, source, crawl, now=now, error=str(exc), settings=settings, status_label="blocked", disable_source=True)
            return outcome
        except Exception as exc:  # noqa: BLE001  适配器或网络错误统一记失败
            outcome.error = f"{type(exc).__name__}: {exc}"
            _mark_failure(db, source, crawl, now=now, error=outcome.error, settings=settings)
            return outcome

        if max_items:
            items = items[:max_items]
        outcome.items_found = len(items)
        for item in items:
            try:
                result = _store_item(db, source, crawl, item, settings, now)
            except Exception as exc:  # noqa: BLE001  单条入库失败不影响整批
                logger.warning("raw_document 入库失败（%s）: %s", item.url, exc)
                db.rollback()
                continue
            if result.duplicate:
                outcome.duplicates += 1
                # T-07 去重过滤 event（命中层级 / 相似度 / 主文章）
                scope = current_scope()
                tracer = get_tracer(settings)
                if scope and scope.trace_id and tracer.enabled:
                    tracer.event(
                        scope.trace_id,
                        "collector.dedup",
                        metadata={
                            "run_id": scope.run_id,
                            "source_id": source.id,
                            "source_key": (source.config or {}).get("seed_key"),
                            "level": result.level,
                            "duplicate_of": result.duplicate_of,
                            "title": (item.title or "")[:120],
                        },
                    )
            if result.new_id is not None:
                outcome.new_document_ids.append(result.new_id)
                outcome.items_new += 1
        db.flush()
        crawl.status = "success"
        crawl.items_found = outcome.items_found
        crawl.items_new = outcome.items_new
        crawl.finished_at = datetime.now(UTC)
        crawl.error = None
        source.last_fetched_at = now
        source.last_status = "success"
        source.consecutive_failures = 0
        db.commit()
        outcome.status = "success"
        return outcome
    finally:
        if own_client:
            client.close()


def collect_source(
    db: Session,
    source: Source,
    *,
    agent_run_id: int | None = None,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
    robots: RobotsChecker | None = None,
    limiter: DomainRateLimiter | None = None,
    max_items: int | None = None,
    now: datetime | None = None,
) -> CollectOutcome:
    """抓取单个信源一次，并在结束后上报 T-06 采集 span（无轨迹上下文时自建独立 trace）。"""
    outcome = _collect_source_impl(
        db,
        source,
        agent_run_id=agent_run_id,
        settings=settings,
        client=client,
        robots=robots,
        limiter=limiter,
        max_items=max_items,
        now=now,
    )
    try:
        effective_settings = settings or get_settings()
        tracer = get_tracer(effective_settings)
        if tracer.enabled:
            scope = current_scope()
            trace_id = (
                scope.trace_id if scope and scope.trace_id
                else tracer.trace_id(f"ai-radar:collect:{source.id}:{outcome.crawl_run_id}")
            )
            failed = outcome.status != "success"
            tracer.span(
                trace_id,
                "collector.crawl_source",
                output={
                    "status": outcome.status, "items_found": outcome.items_found, "items_new": outcome.items_new,
                    "duplicates": outcome.duplicates, "error": outcome.error,
                },
                metadata={
                    "run_id": scope.run_id if scope else None,
                    "source_id": source.id,
                    "source_key": (source.config or {}).get("seed_key"),
                    "credibility_tier": source.credibility_tier,
                    "fetch_method": source.fetch_method,
                    "crawl_run_id": outcome.crawl_run_id,
                    "status": outcome.status,
                    "items_found": outcome.items_found,
                    "items_new": outcome.items_new,
                    "duplicates": outcome.duplicates,
                    "robots_allowed": source.robots_allowed,
                    "auto_disabled": not bool(source.enabled),
                    "consecutive_failures": source.consecutive_failures,
                    "error": (outcome.error or "")[:300] or None,
                },
                level="ERROR" if failed else "DEFAULT",
                status_message=(outcome.error or None) if failed else None,
            ).end()
            if scope is None:
                tracer.flush()
    except Exception as exc:  # noqa: BLE001  埋点失败不影响采集
        logger.debug("T-06 埋点失败: %s", exc)
    return outcome
