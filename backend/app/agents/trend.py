"""Trend Agent（DEVELOPMENT_PLAN §6.2.5）。

职责：外部信号采集 → 每日主题/实体指标（heat_v1，按事件计数）→ 四类趋势信号 →
强模型证据化解读。所有结论必须带 evidence 中的 article_id，数值只来自指标表。
"""

from __future__ import annotations

import json
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.collectors.external import capture_external_signals
from app.core.config import Settings, get_settings
from app.core.llm import LLMClient, LLMError, extract_json
from app.core.observability import current_scope, get_tracer, summarize_messages
from app.db.models import (
    Article,
    ArticleEntity,
    ArticleTopic,
    Entity,
    EntityMetricDaily,
    ExternalSignal,
    Source,
    Topic,
    TopicMetricDaily,
    TrendSignal,
)
from app.prompts.trend import PROMPT_VERSION, TREND_EXPLAIN_SYSTEM
from app.runtime.context import AgentContext
from app.runtime.errors import AgentError, AgentNotImplementedError
from app.runtime.recorder import record_step
from app.services.heat import DEFAULT_HEAT_FORMULA, HeatFormula
from app.services.trends import (
    cooccurrence_pairs,
    growth_rate_7d,
    is_declining,
    is_emerging,
    is_surging,
    zscore,
)

logger = logging.getLogger(__name__)

TREND_TYPE_LABELS = {
    "emerging": "新兴话题",
    "surging": "热度飙升",
    "declining": "热度衰退",
    "co_occurrence": "实体共现",
}


@dataclass
class _Acc:
    events: set[int] = field(default_factory=set)
    articles: int = 0
    weighted_score: float = 0.0
    sources: dict[int, float] = field(default_factory=dict)
    article_ids: set[int] = field(default_factory=set)


@dataclass
class _Signal:
    trend_type: str
    period_start: date
    period_end: date
    strength: float
    topic_id: int | None
    entity_id: int | None
    metrics: dict[str, Any]
    evidence: list[dict[str, Any]]
    explanation: str | None = None


class TrendAgent:
    name = "trend"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        llm: Any = None,
        formula: HeatFormula | None = None,
        http_client: Any = None,
        sleep: Any = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or LLMClient(self.settings)
        self.formula = formula or DEFAULT_HEAT_FORMULA
        self._http_client = http_client
        self._sleep = sleep

    def run(self, ctx: AgentContext, action: str = "weekly_trends", **_: Any) -> dict[str, Any]:
        if ctx.db is None:
            raise AgentError("数据库会话不可用")
        if action == "capture_signals":
            return self._capture(ctx)
        if action == "compute_metrics":
            return self._compute_action(ctx)
        if action == "detect_signals":
            return self._detect_action(ctx)
        if action in ("weekly_trends", "daily_trends", "trends"):
            return self._weekly(ctx)
        raise AgentNotImplementedError(f"trend 不支持动作 {action!r}")

    # ------------------------------------------------------------------ window
    def _window(self, params: dict[str, Any], default_days: int | None = None) -> tuple[date, date]:
        tz = ZoneInfo(self.settings.app_timezone)
        today = datetime.now(tz).date()
        days = int(params.get("window_days") or default_days or self.settings.trend_window_days)
        end = params.get("period_end")
        end = date.fromisoformat(end) if isinstance(end, str) else (end or today)
        start = params.get("period_start")
        start = date.fromisoformat(start) if isinstance(start, str) else (start or end - timedelta(days=max(1, days) - 1))
        return start, end

    # --------------------------------------------------------------- capturing
    def _capture(self, ctx: AgentContext) -> dict[str, Any]:
        params = ctx.params or {}
        result = capture_external_signals(
            ctx.db,
            self.settings,
            limit=int(params.get("limit") or 50),
            client=self._http_client,
        )
        record_step(
            ctx.db,
            ctx.run_id,
            agent_name="trend",
            tool_name="capture_external_signals",
            input={"limit": int(params.get("limit") or 50)},
            output={key: value for key, value in result.items() if key != "failures"},
            status="error" if result["failures"] else "ok",
            error=json.dumps(result["failures"][:3], ensure_ascii=False) if result["failures"] else None,
        )
        ctx.step_no += 1
        return result

    # ------------------------------------------------------------------ metrics
    def _compute_action(self, ctx: AgentContext) -> dict[str, Any]:
        params = ctx.params or {}
        end = params.get("period_end")
        end = date.fromisoformat(end) if isinstance(end, str) else date.today()
        days = int(params.get("recompute_days") or self.settings.trend_recompute_days)
        start = end - timedelta(days=max(1, days) - 1)
        counts = self._compute_metrics(ctx, start, end)
        return {"period_start": start.isoformat(), "period_end": end.isoformat(), **counts}

    def _compute_metrics(self, ctx: AgentContext, start: date, end: date) -> dict[str, Any]:
        db = ctx.db
        tz = ZoneInfo(self.settings.app_timezone)
        articles, sources = self._load_articles(db, start, end, tz)
        article_ids = [int(article.id) for article, _ in articles]
        topics_by_article, entities_by_article = self._load_links(db, article_ids)
        signals = self._load_signals(db, article_ids, start - timedelta(days=7), end, tz)

        topic_acc: dict[tuple[int, date], _Acc] = defaultdict(_Acc)
        entity_acc: dict[tuple[int, date], _Acc] = defaultdict(_Acc)
        for article, weight in articles:
            day = self._article_day(article, tz)
            if day is None or day < start or day > end:
                continue
            score = float(article.final_score or 0)
            for topic_id in topics_by_article.get(int(article.id), []):
                acc = topic_acc[(int(topic_id), day)]
                acc.articles += 1
                acc.article_ids.add(int(article.id))
                acc.weighted_score += score * weight
                acc.sources[int(article.source_id)] = weight
                if article.event_id is not None:
                    acc.events.add(int(article.event_id))
            for entity_id in entities_by_article.get(int(article.id), []):
                acc = entity_acc[(int(entity_id), day)]
                acc.articles += 1
                acc.article_ids.add(int(article.id))
                acc.weighted_score += score * weight
                acc.sources[int(article.source_id)] = weight
                if article.event_id is not None:
                    acc.events.add(int(article.event_id))

        topic_rows = self._upsert_metrics(
            db, topic_acc, signals, start, end, TopicMetricDaily, "topic_id"
        )
        entity_rows = self._upsert_metrics(
            db, entity_acc, signals, start, end, EntityMetricDaily, "entity_id"
        )
        db.commit()
        record_step(
            db,
            ctx.run_id,
            agent_name="trend",
            tool_name="compute_daily_metrics",
            input={"period_start": start.isoformat(), "period_end": end.isoformat()},
            output={"topic_days": topic_rows, "entity_days": entity_rows, "formula": self.formula.version},
        )
        ctx.step_no += 1
        return {"topic_days": topic_rows, "entity_days": entity_rows, "formula_version": self.formula.version}

    def _load_articles(self, db: Session, start: date, end: date, tz: ZoneInfo) -> tuple[list[tuple[Article, float]], dict[int, Source]]:
        start_dt = datetime.combine(start, dtime.min, tzinfo=tz).astimezone(UTC)
        end_dt = datetime.combine(end, dtime.max, tzinfo=tz).astimezone(UTC)
        rows = db.execute(
            select(Article, Source)
            .join(Source, Source.id == Article.source_id)
            .where(
                Article.status.in_(("analyzed", "reviewed")),
                Article.duplicate_of.is_(None),
                or_(Article.published_at.between(start_dt, end_dt), Article.analyzed_at.between(start_dt, end_dt)),
            )
        ).all()
        sources = {int(s.id): s for s in db.scalars(select(Source)).all()}
        return [(row[0], float(row[1].source_weight or 1.0)) for row in rows], sources

    @staticmethod
    def _article_day(article: Article, tz: ZoneInfo) -> date | None:
        value = article.published_at or article.analyzed_at
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(tz).date()

    @staticmethod
    def _load_links(db: Session, article_ids: list[int]) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
        topics: dict[int, list[int]] = defaultdict(list)
        entities: dict[int, list[int]] = defaultdict(list)
        if not article_ids:
            return topics, entities
        for article_id, topic_id in db.execute(
            select(ArticleTopic.article_id, ArticleTopic.topic_id).where(ArticleTopic.article_id.in_(article_ids))
        ).all():
            topics[int(article_id)].append(int(topic_id))
        for article_id, entity_id in db.execute(
            select(ArticleEntity.article_id, ArticleEntity.entity_id).where(ArticleEntity.article_id.in_(article_ids))
        ).all():
            entities[int(article_id)].append(int(entity_id))
        return topics, entities

    def _load_signals(
        self, db: Session, article_ids: list[int], start: date, end: date, tz: ZoneInfo
    ) -> dict[int, list[tuple[date, str, int]]]:
        result: dict[int, list[tuple[date, str, int]]] = defaultdict(list)
        if not article_ids:
            return result
        start_dt = datetime.combine(start, dtime.min, tzinfo=tz).astimezone(UTC)
        end_dt = datetime.combine(end, dtime.max, tzinfo=tz).astimezone(UTC)
        rows = db.execute(
            select(ExternalSignal.article_id, ExternalSignal.signal_type, ExternalSignal.value, ExternalSignal.captured_at)
            .where(
                ExternalSignal.article_id.in_(article_ids),
                ExternalSignal.captured_at.between(start_dt, end_dt),
            )
        ).all()
        for article_id, signal_type, value, captured_at in rows:
            captured = captured_at if captured_at.tzinfo else captured_at.replace(tzinfo=UTC)
            result[int(article_id)].append((captured.astimezone(tz).date(), str(signal_type), int(value or 0)))
        return result

    def _upsert_metrics(
        self,
        db: Session,
        acc_map: dict[tuple[int, date], _Acc],
        signals: dict[int, list[tuple[date, str, int]]],
        start: date,
        end: date,
        model: Any,
        key_field: str,
    ) -> int:
        if not acc_map:
            return 0
        keys = sorted({key for key in acc_map})
        ids = sorted({key[0] for key in keys})
        existing = {
            (int(getattr(row, key_field)), row.metric_date): row
            for row in db.scalars(
                select(model).where(
                    getattr(model, key_field).in_(ids),
                    model.metric_date.between(start - timedelta(days=7), end),
                )
            ).all()
        }
        # 先写当日基础指标
        for (target_id, day), acc in acc_map.items():
            stars = self._stars_delta(acc, signals, day)
            discussion = self._discussion(acc, signals, day)
            heat = self.formula.compute(
                event_count=len(acc.events),
                source_weight_sum=round(sum(acc.sources.values()), 4),
                github_stars_delta_7d=max(0, stars),
                discussion_count_7d=max(0, discussion),
            )
            row = existing.get((target_id, day))
            if row is None:
                row = model(**{key_field: target_id, "metric_date": day})
                db.add(row)
                existing[(target_id, day)] = row
            row.event_count = len(acc.events)
            row.article_count = acc.articles
            row.weighted_score = Decimal(str(round(acc.weighted_score, 4)))
            row.source_count = len(acc.sources)
            row.github_stars_delta = max(0, stars)
            row.discussion_count = max(0, discussion)
            row.heat_score = Decimal(str(heat))
            row.heat_formula_version = self.formula.version

        # 再算 7 日增长率（允许引用窗口外的历史指标）
        db.flush()
        for (target_id, day) in keys:
            row = existing.get((target_id, day))
            if row is None:
                continue
            previous = existing.get((target_id, day - timedelta(days=7)))
            if previous is None:
                previous = db.get(model, (target_id, day - timedelta(days=7)))
            previous_heat = float(previous.heat_score) if previous is not None else None
            growth = growth_rate_7d(float(row.heat_score), previous_heat)
            row.growth_rate_7d = Decimal(str(growth)) if growth is not None else None
        return len(keys)

    @staticmethod
    def _stars_delta(acc: _Acc, signals: dict[int, list[tuple[date, str, int]]], day: date) -> int:
        values: list[int] = []
        for article_id in acc.article_ids:
            for captured_day, signal_type, value in signals.get(article_id, []):
                if signal_type == "github_stars" and day - timedelta(days=7) <= captured_day <= day:
                    values.append(value)
        if len(values) < 2:
            return 0
        return max(values) - min(values)

    @staticmethod
    def _discussion(acc: _Acc, signals: dict[int, list[tuple[date, str, int]]], day: date) -> int:
        total = 0
        for article_id in acc.article_ids:
            for captured_day, signal_type, value in signals.get(article_id, []):
                if signal_type in (
                    "hn_points", "hn_comments", "reddit_score", "reddit_comments", "hf_likes"
                ) and day - timedelta(days=7) <= captured_day <= day:
                    total += value
        return total

    # ------------------------------------------------------------------ signals
    def _detect_action(self, ctx: AgentContext) -> dict[str, Any]:
        start, end = self._window(ctx.params or {})
        return self._detect(ctx, start, end)

    def _detect(self, ctx: AgentContext, start: date, end: date) -> dict[str, Any]:
        db = ctx.db
        settings = self.settings
        topics = {int(t.id): t for t in db.scalars(select(Topic)).all()}
        entities = {int(e.id): e for e in db.scalars(select(Entity)).all()}

        topic_metrics = db.scalars(
            select(TopicMetricDaily).where(TopicMetricDaily.metric_date.between(start, end))
        ).all()
        entity_metrics = db.scalars(
            select(EntityMetricDaily).where(EntityMetricDaily.metric_date.between(start, end))
        ).all()

        topic_series: dict[int, dict[date, TopicMetricDaily]] = defaultdict(dict)
        for row in topic_metrics:
            topic_series[int(row.topic_id)][row.metric_date] = row
        entity_series: dict[int, dict[date, EntityMetricDaily]] = defaultdict(dict)
        for row in entity_metrics:
            entity_series[int(row.entity_id)][row.metric_date] = row

        events_window = self._events_in_window(db, start, end)
        event_first_hand = self._event_first_hand(db, set(events_window))
        evidence_by_topic = self._evidence_by_topic(db, start, end)
        evidence_by_entity = self._evidence_by_entity(db, start, end)

        signals: list[_Signal] = []
        for topic_id, series in topic_series.items():
            topic = topics.get(topic_id)
            if topic is None:
                continue
            days = sorted(series)
            heats = [float(series[d].heat_score) for d in days]
            growths = [float(series[d].growth_rate_7d) if series[d].growth_rate_7d is not None else None for d in days]
            events_7d = sum(int(series[d].event_count) for d in days[-7:])
            prior = self._topic_events_prior(db, topic_id, start, settings.trend_emerging_prior_days)
            first_hand = sum(
                1
                for event_id in {eid for eid in events_window if topic_id in events_window[eid].get("topics", set())}
                if event_first_hand.get(event_id, 0) >= 1
            )
            evidence = evidence_by_topic.get(topic_id, [])[:5]
            metrics = {
                "topic": topic.name,
                "heat_score": round(heats[-1], 4) if heats else 0.0,
                "events_7d": events_7d,
                "events_prior_30d": prior,
                "growth_rate_7d": growths[-1] if growths else None,
            }
            if is_emerging(events_7d, prior, settings.trend_emerging_min_events):
                signals.append(
                    _Signal(
                        trend_type="emerging",
                        period_start=days[0],
                        period_end=days[-1],
                        strength=round(min(1.0, events_7d / max(1, settings.trend_emerging_min_events * 2)), 4),
                        topic_id=topic_id,
                        entity_id=None,
                        metrics=metrics,
                        evidence=evidence,
                    )
                )
            if is_surging(
                growths[-1] if growths else None,
                first_hand,
                zscore(heats[-1], heats) if heats else None,
                settings.trend_surge_growth,
            ):
                signals.append(
                    _Signal(
                        trend_type="surging",
                        period_start=days[0],
                        period_end=days[-1],
                        strength=round(min(1.0, (growths[-1] or 0) / max(0.01, settings.trend_surge_growth * 2)), 4),
                        topic_id=topic_id,
                        entity_id=None,
                        metrics=metrics,
                        evidence=evidence,
                    )
                )
            if is_declining(growths, settings.trend_decline_growth) and any(
                g is not None and g >= settings.trend_surge_growth for g in growths
            ):
                signals.append(
                    _Signal(
                        trend_type="declining",
                        period_start=days[0],
                        period_end=days[-1],
                        strength=round(min(1.0, abs(growths[-1] or 0)), 4),
                        topic_id=topic_id,
                        entity_id=None,
                        metrics=metrics,
                        evidence=evidence,
                    )
                )

        # 实体层：飙升/衰退
        for entity_id, series in entity_series.items():
            entity = entities.get(entity_id)
            if entity is None:
                continue
            days = sorted(series)
            heats = [float(series[d].heat_score) for d in days]
            growths = [float(series[d].growth_rate_7d) if series[d].growth_rate_7d is not None else None for d in days]
            evidence = evidence_by_entity.get(entity_id, [])[:5]
            metrics = {
                "entity": entity.canonical_name,
                "heat_score": round(heats[-1], 4) if heats else 0.0,
                "growth_rate_7d": growths[-1] if growths else None,
            }
            if is_surging(growths[-1] if growths else None, 0, zscore(heats[-1], heats) if heats else None, settings.trend_surge_growth):
                signals.append(
                    _Signal(
                        trend_type="surging",
                        period_start=days[0],
                        period_end=days[-1],
                        strength=round(min(1.0, (growths[-1] or 0) / max(0.01, settings.trend_surge_growth * 2)), 4),
                        topic_id=None,
                        entity_id=entity_id,
                        metrics=metrics,
                        evidence=evidence,
                    )
                )

        # 共现
        event_entities: dict[int, set[int]] = {
            event_id: set(payload.get("entities", set())) for event_id, payload in events_window.items()
        }
        pairs = cooccurrence_pairs(
            event_entities, settings.trend_cooccurrence_min_events, settings.trend_cooccurrence_lift
        )
        for (left, right), stats in pairs.items():
            left_name = entities[left].canonical_name if left in entities else str(left)
            right_name = entities[right].canonical_name if right in entities else str(right)
            article_ids = self._pair_evidence_articles(db, events_window, left, right)
            if not article_ids:
                continue
            signals.append(
                _Signal(
                    trend_type="co_occurrence",
                    period_start=start,
                    period_end=end,
                    strength=round(min(1.0, float(stats["lift"]) / max(1.0, settings.trend_cooccurrence_lift * 2)), 4),
                    topic_id=None,
                    entity_id=left,
                    metrics={"entities": [left_name, right_name], "co_events": stats["count"], "lift": stats["lift"]},
                    evidence=[{"article_id": aid} for aid in article_ids[:5]],
                )
            )

        self._explain(ctx, signals)
        written = self._save_signals(ctx, signals)
        record_step(
            db,
            ctx.run_id,
            agent_name="trend",
            tool_name="detect_signals",
            input={"period_start": start.isoformat(), "period_end": end.isoformat()},
            output={"signals": written, "by_type": self._count_types(signals)},
        )
        ctx.step_no += 1
        return {
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "signals": written,
            "by_type": self._count_types(signals),
        }

    def _weekly(self, ctx: AgentContext) -> dict[str, Any]:
        params = ctx.params or {}
        start, end = self._window(params)
        recompute_start = max(start - timedelta(days=7), end - timedelta(days=self.settings.trend_recompute_days - 1))
        metrics = self._compute_metrics(ctx, recompute_start, end)
        detected = self._detect(ctx, start, end)
        return {
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "metrics": metrics,
            "signals": detected["signals"],
            "by_type": detected["by_type"],
        }

    # ----------------------------------------------------------------- evidence
    @staticmethod
    def _events_in_window(db: Session, start: date, end: date) -> dict[int, dict[str, Any]]:
        rows = db.execute(
            select(Article.event_id, Article.id, ArticleTopic.topic_id, ArticleEntity.entity_id)
            .outerjoin(ArticleTopic, ArticleTopic.article_id == Article.id)
            .outerjoin(ArticleEntity, ArticleEntity.article_id == Article.id)
            .where(
                Article.event_id.is_not(None),
                Article.status.in_(("analyzed", "reviewed")),
                Article.duplicate_of.is_(None),
                or_(
                    Article.published_at.between(
                        datetime.combine(start, dtime.min, tzinfo=UTC), datetime.combine(end, dtime.max, tzinfo=UTC)
                    ),
                    Article.analyzed_at.between(
                        datetime.combine(start, dtime.min, tzinfo=UTC), datetime.combine(end, dtime.max, tzinfo=UTC)
                    ),
                ),
            )
        ).all()
        result: dict[int, dict[str, Any]] = {}
        for event_id, article_id, topic_id, entity_id in rows:
            payload = result.setdefault(int(event_id), {"articles": set(), "topics": set(), "entities": set()})
            payload["articles"].add(int(article_id))
            if topic_id is not None:
                payload["topics"].add(int(topic_id))
            if entity_id is not None:
                payload["entities"].add(int(entity_id))
        return result

    @staticmethod
    def _event_first_hand(db: Session, event_ids: set[int]) -> dict[int, int]:
        if not event_ids:
            return {}
        tiers = {int(s.id): int(s.credibility_tier) for s in db.scalars(select(Source)).all()}
        rows = db.execute(
            select(Article.event_id, Article.source_id).where(Article.event_id.in_(event_ids))
        ).all()
        result: dict[int, set[int]] = defaultdict(set)
        for event_id, source_id in rows:
            if tiers.get(int(source_id), 4) <= 2:
                result[int(event_id)].add(int(source_id))
        return {event_id: len(sources) for event_id, sources in result.items()}

    @staticmethod
    def _event_articles(db: Session, event_ids: set[int]) -> dict[int, list[int]]:
        if not event_ids:
            return {}
        result: dict[int, list[int]] = defaultdict(list)
        for event_id, article_id in db.execute(
            select(Article.event_id, Article.id).where(Article.event_id.in_(event_ids))
        ).all():
            result[int(event_id)].append(int(article_id))
        return result

    @staticmethod
    def _evidence_by_topic(db: Session, start: date, end: date) -> dict[int, list[dict[str, Any]]]:
        rows = db.execute(
            select(ArticleTopic.topic_id, Article.id, Article.event_id)
            .join(Article, Article.id == ArticleTopic.article_id)
            .where(
                Article.status.in_(("analyzed", "reviewed")),
                Article.duplicate_of.is_(None),
                or_(
                    Article.published_at.between(
                        datetime.combine(start, dtime.min, tzinfo=UTC), datetime.combine(end, dtime.max, tzinfo=UTC)
                    ),
                    Article.analyzed_at.between(
                        datetime.combine(start, dtime.min, tzinfo=UTC), datetime.combine(end, dtime.max, tzinfo=UTC)
                    ),
                ),
            )
        ).all()
        result: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for topic_id, article_id, event_id in rows:
            item: dict[str, Any] = {"article_id": int(article_id)}
            if event_id is not None:
                item["event_id"] = int(event_id)
            if len(result[int(topic_id)]) < 5:
                result[int(topic_id)].append(item)
        return result

    @staticmethod
    def _evidence_by_entity(db: Session, start: date, end: date) -> dict[int, list[dict[str, Any]]]:
        rows = db.execute(
            select(ArticleEntity.entity_id, Article.id, Article.event_id)
            .join(Article, Article.id == ArticleEntity.article_id)
            .where(
                Article.status.in_(("analyzed", "reviewed")),
                Article.duplicate_of.is_(None),
                or_(
                    Article.published_at.between(
                        datetime.combine(start, dtime.min, tzinfo=UTC), datetime.combine(end, dtime.max, tzinfo=UTC)
                    ),
                    Article.analyzed_at.between(
                        datetime.combine(start, dtime.min, tzinfo=UTC), datetime.combine(end, dtime.max, tzinfo=UTC)
                    ),
                ),
            )
        ).all()
        result: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for entity_id, article_id, event_id in rows:
            item: dict[str, Any] = {"article_id": int(article_id)}
            if event_id is not None:
                item["event_id"] = int(event_id)
            if len(result[int(entity_id)]) < 5:
                result[int(entity_id)].append(item)
        return result

    @staticmethod
    def _pair_evidence_articles(db: Session, events_window: dict[int, dict[str, Any]], left: int, right: int) -> list[int]:
        result: list[int] = []
        for payload in events_window.values():
            if left in payload.get("entities", set()) and right in payload.get("entities", set()):
                result.extend(sorted(payload.get("articles", set()))[:2])
            if len(result) >= 5:
                break
        return result[:5]

    def _topic_events_prior(self, db: Session, topic_id: int, start: date, days: int) -> int:
        cutoff_start = start - timedelta(days=days)
        cutoff_end = start - timedelta(days=1)
        events = db.scalar(
            select(func.count(func.distinct(Article.event_id)))
            .join(ArticleTopic, ArticleTopic.article_id == Article.id)
            .where(
                ArticleTopic.topic_id == topic_id,
                Article.event_id.is_not(None),
                or_(
                    Article.published_at.between(
                        datetime.combine(cutoff_start, dtime.min, tzinfo=UTC),
                        datetime.combine(cutoff_end, dtime.max, tzinfo=UTC),
                    ),
                    Article.analyzed_at.between(
                        datetime.combine(cutoff_start, dtime.min, tzinfo=UTC),
                        datetime.combine(cutoff_end, dtime.max, tzinfo=UTC),
                    ),
                ),
            )
        )
        return int(events or 0)

    # -------------------------------------------------------------- explanation
    def _explain(self, ctx: AgentContext, signals: list[_Signal]) -> None:
        if not signals:
            return
        available = getattr(self.llm, "available", None)
        if available is None or not available("strong"):
            for signal in signals:
                signal.explanation = self._template_explanation(signal)
            return
        payload = []
        for idx, signal in enumerate(signals, start=1):
            article_ids = [int(item["article_id"]) for item in signal.evidence if item.get("article_id")]
            payload.append(
                {
                    "index": idx,
                    "trend_type": signal.trend_type,
                    "metrics": signal.metrics,
                    "evidence_articles": article_ids,
                }
            )
        messages = [
            {"role": "system", "content": TREND_EXPLAIN_SYSTEM},
            {"role": "user", "content": json.dumps({"signals": payload}, ensure_ascii=False)},
        ]
        scope = current_scope()
        tracer = get_tracer(self.settings)
        trace_id = scope.trace_id if scope else None
        started = time.perf_counter()
        try:
            resp = self.llm.chat("strong", messages, max_tokens=1600, temperature=0.0, json_mode=True)
            data = extract_json(resp.text)
        except LLMError as exc:
            record_step(
                ctx.db,
                ctx.run_id,
                agent_name="trend",
                tool_name="explain_signals",
                status="error",
                error=str(exc)[:500],
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            ctx.step_no += 1
            for signal in signals:
                signal.explanation = self._template_explanation(signal)
            return
        ctx.tokens_used += resp.tokens_in + resp.tokens_out
        explanations = data.get("explanations") or []
        by_index: dict[int, str] = {}
        for item in explanations:
            if not isinstance(item, dict):
                continue
            try:
                index = int(item.get("index"))
            except (TypeError, ValueError):
                continue
            text = str(item.get("text") or "").strip()
            if text:
                by_index[index] = text
        for idx, signal in enumerate(signals, start=1):
            allowed = {int(item["article_id"]) for item in signal.evidence if item.get("article_id")}
            text = by_index.get(idx)
            if text and allowed and any(f"[{aid}]" in text for aid in allowed):
                signal.explanation = text[:1000]
            else:
                signal.explanation = self._template_explanation(signal)
        record_step(
            ctx.db,
            ctx.run_id,
            agent_name="trend",
            tool_name="explain_signals",
            input={"signals": len(signals), "prompt_version": PROMPT_VERSION},
            output={"explained": len(by_index), "fallback": sum(1 for s in signals if s.explanation == self._template_explanation(s))},
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            latency_ms=int((time.perf_counter() - started) * 1000),
            cost_usd=resp.cost_usd,
        )
        ctx.step_no += 1
        if trace_id and tracer.enabled:
            tracer.generation(
                trace_id,
                "trend.explain",
                model=resp.model,
                input={"signals": payload, "messages": summarize_messages(messages)},
                output={"explanations": by_index},
                metadata={
                    "run_id": ctx.run_id,
                    "agent_name": "trend",
                    "prompt_version": PROMPT_VERSION,
                    "signal_count": len(signals),
                },
                usage_details={"input": resp.tokens_in, "output": resp.tokens_out, "total": resp.tokens_in + resp.tokens_out},
                version=PROMPT_VERSION,
            ).end()

    @staticmethod
    def _template_explanation(signal: _Signal) -> str:
        evidence = [int(item["article_id"]) for item in signal.evidence if item.get("article_id")]
        cite = "".join(f"[{aid}]" for aid in evidence[:3])
        metrics = signal.metrics
        if signal.trend_type == "co_occurrence":
            names = metrics.get("entities") or ["实体A", "实体B"]
            return f"{names[0]} 与 {names[1]} 在本周期共现 {metrics.get('co_events')} 次（提升度 {metrics.get('lift')}）。{cite}"
        name = metrics.get("topic") or metrics.get("entity") or "该主题"
        heat = metrics.get("heat_score")
        if signal.trend_type == "declining":
            return f"{name} 近 7 天热度连续回落，7 日增长率 {metrics.get('growth_rate_7d')}。{cite}"
        return f"{name} 本周期热度 {heat}，7 日事件数 {metrics.get('events_7d', '-')}。{cite}"

    # -------------------------------------------------------------------- saving
    def _save_signals(self, ctx: AgentContext, signals: list[_Signal]) -> int:
        db = ctx.db
        written = 0
        for signal in signals:
            if not signal.evidence:
                continue
            existing = db.scalar(
                select(TrendSignal).where(
                    TrendSignal.trend_type == signal.trend_type,
                    TrendSignal.topic_id == signal.topic_id,
                    TrendSignal.entity_id == signal.entity_id,
                    TrendSignal.period_start == signal.period_start,
                    TrendSignal.period_end == signal.period_end,
                )
            )
            if existing is None:
                existing = TrendSignal(
                    trend_type=signal.trend_type,
                    topic_id=signal.topic_id,
                    entity_id=signal.entity_id,
                    period_start=signal.period_start,
                    period_end=signal.period_end,
                    strength=Decimal(str(signal.strength)),
                    explanation=signal.explanation,
                    evidence=signal.evidence,
                    detector_version=self.settings.detector_version,
                )
                db.add(existing)
            else:
                existing.strength = Decimal(str(signal.strength))
                existing.explanation = signal.explanation
                existing.evidence = signal.evidence
                existing.detector_version = self.settings.detector_version
            written += 1
        db.commit()
        return written

    @staticmethod
    def _count_types(signals: list[_Signal]) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for signal in signals:
            counts[signal.trend_type] += 1
        return dict(counts)
