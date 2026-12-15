import math

import pytest

from app.services.heat import DEFAULT_HEAT_FORMULA, HEAT_FORMULA_VERSION, growth_rate


def test_version():
    assert HEAT_FORMULA_VERSION == "heat_v1"
    assert DEFAULT_HEAT_FORMULA.version == "heat_v1"


def test_zero_inputs_is_zero():
    assert DEFAULT_HEAT_FORMULA.compute(event_count=0, source_weight_sum=0.0) == 0.0


def test_formula_matches_definition():
    f = DEFAULT_HEAT_FORMULA
    heat = f.compute(event_count=10, source_weight_sum=3.0, github_stars_delta_7d=500, discussion_count_7d=250)
    expected = 12 * math.log1p(10) + 15 * 3.0 + 4 * math.log1p(500 / 100) + 2 * math.log1p(250 / 100)
    assert heat == pytest.approx(expected, abs=1e-4)


def test_event_count_is_log_scaled():
    f = DEFAULT_HEAT_FORMULA
    one = f.compute(event_count=1, source_weight_sum=0.0)
    two = f.compute(event_count=2, source_weight_sum=0.0)
    assert 0 < one < two < one * 2  # ln 增长，避免转载放大


def test_negative_inputs_rejected():
    with pytest.raises(ValueError):
        DEFAULT_HEAT_FORMULA.compute(event_count=-1, source_weight_sum=0.0)
    with pytest.raises(ValueError):
        DEFAULT_HEAT_FORMULA.compute(event_count=1, source_weight_sum=1.0, github_stars_delta_7d=-5)


def test_growth_rate():
    assert growth_rate(150.0, 100.0) == 0.5
    assert growth_rate(50.0, 100.0) == -0.5
    assert growth_rate(10.0, 0.0) is None
