"""趋势计算辅助（DEVELOPMENT_PLAN §6.2.5）：日期窗口、信号阈值判定、共现提升度。

纯函数便于单测；数据库读写与模型调用在 `app/agents/trend.py`。
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from statistics import mean, pstdev


def day_list(start: date, end: date) -> list[date]:
    if end < start:
        return []
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def growth_rate_7d(current: float, previous: float | None) -> float | None:
    if previous is None or previous <= 0:
        return None
    return round((current - previous) / previous, 4)


def zscore(value: float, series: Sequence[float]) -> float | None:
    values = [float(v) for v in series]
    if len(values) < 3:
        return None
    std = pstdev(values)
    if std == 0:
        return None
    return round((float(value) - mean(values)) / std, 4)


def is_emerging(events_7d: int, events_prior_30d: int, min_events: int) -> bool:
    """新兴话题：近 7 天事件数达阈值且此前 30 天几乎空白。"""
    return events_7d >= min_events and events_prior_30d <= 1


def is_surging(growth: float | None, first_hand_events: int, z: float | None, threshold: float) -> bool:
    if growth is None or growth < threshold:
        return False
    return first_hand_events >= 2 or (z is not None and z >= 2)


def is_declining(recent_growths: Sequence[float | None], threshold: float) -> bool:
    """连续 3 天 7 日增长率 ≤ 阈值（缺失值视为不满足）。"""
    window = list(recent_growths)[-3:]
    if len(window) < 3 or any(value is None for value in window):
        return False
    return all(float(value) <= threshold for value in window)  # type: ignore[arg-type]


def cooccurrence_pairs(
    event_entities: Mapping[int, set[int]], min_events: int, lift_threshold: float
) -> dict[tuple[int, int], dict[str, float]]:
    """事件-实体共现：返回 {(entity_a, entity_b): {count, lift}}，仅保留达阈值且提升度达标者。"""
    pair_events: dict[tuple[int, int], set[int]] = {}
    entity_events: dict[int, set[int]] = {}
    total_events = 0
    for event_id, entities in event_entities.items():
        if not entities:
            continue
        total_events += 1
        for entity_id in entities:
            entity_events.setdefault(int(entity_id), set()).add(int(event_id))
        ordered = sorted(int(e) for e in entities)
        for idx, left in enumerate(ordered):
            for right in ordered[idx + 1 :]:
                pair_events.setdefault((left, right), set()).add(int(event_id))
    if total_events == 0:
        return {}
    result: dict[tuple[int, int], dict[str, float]] = {}
    for pair, events in pair_events.items():
        count = len(events)
        if count < min_events:
            continue
        left_count = len(entity_events.get(pair[0], set()))
        right_count = len(entity_events.get(pair[1], set()))
        expected = (left_count / total_events) * (right_count / total_events) * total_events
        lift = round(count / expected, 4) if expected > 0 else 0.0
        if lift >= lift_threshold:
            result[pair] = {"count": count, "lift": lift}
    return result


def normalize_heat(values: Iterable[float]) -> list[float]:
    return [round(float(value), 4) for value in values]


def log_scaled(value: float, scale: float = 100.0) -> float:
    return round(math.log1p(max(float(value), 0.0) / scale), 4)
