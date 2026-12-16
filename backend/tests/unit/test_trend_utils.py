"""趋势计算纯函数单测（窗口/增长率/信号阈值/共现）。"""

from datetime import date

from app.services.trends import (
    cooccurrence_pairs,
    day_list,
    growth_rate_7d,
    is_declining,
    is_emerging,
    is_surging,
    log_scaled,
    zscore,
)


def test_day_list_and_growth_rate():
    assert day_list(date(2026, 12, 1), date(2026, 12, 3)) == [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
    assert day_list(date(2026, 12, 3), date(2026, 12, 1)) == []
    assert growth_rate_7d(20.0, 10.0) == 1.0
    assert growth_rate_7d(10.0, 0.0) is None


def test_is_emerging_and_surging_and_declining():
    assert is_emerging(3, 1, 3) is True
    assert is_emerging(3, 2, 3) is False
    assert is_surging(1.2, 2, None, 1.0) is True
    assert is_surging(0.5, 5, 3.0, 1.0) is False
    assert is_surging(1.5, 0, 2.5, 1.0) is True
    assert is_declining([-0.5, -0.6, -0.7], -0.4) is True
    assert is_declining([-0.5, None, -0.7], -0.4) is False
    assert is_declining([-0.5, -0.2, -0.7], -0.4) is False


def test_zscore_and_log_scaled():
    assert zscore(10.0, [1.0, 1.0, 1.0]) is None
    assert zscore(3.0, [1.0, 2.0, 3.0]) is not None
    assert log_scaled(0) == 0.0


def test_cooccurrence_pairs_threshold_and_lift():
    event_entities = {
        1: {10, 11},
        2: {10, 11},
        3: {10, 11},
        4: {10},
        5: {11},
    }
    pairs = cooccurrence_pairs(event_entities, min_events=3, lift_threshold=0.1)
    assert (10, 11) in pairs
    assert pairs[(10, 11)]["count"] == 3
    assert cooccurrence_pairs(event_entities, min_events=4, lift_threshold=0.1) == {}
