"""模型单价表与 cost_usd 估算单测（TD-09）。"""

from __future__ import annotations

from app.core.config import Settings
from app.services.pricing import cost_details, estimate_cost, pricing_table, tier_price


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "llm_strong_input_price_per_1k": 0.001,
        "llm_strong_output_price_per_1k": 0.002,
        "llm_small_input_price_per_1k": 0.0001,
        "llm_small_output_price_per_1k": 0.0002,
    }
    base.update(overrides)
    return Settings(**base)


def test_tier_price_and_table():
    settings = _settings()
    assert tier_price(settings, "strong").configured is True
    assert tier_price(settings, "medium").configured is False
    table = pricing_table(settings)
    assert table["version"] == settings.pricing_version
    assert table["unit"] == "usd_per_1k_tokens"
    assert table["tiers"]["strong"]["input_per_1k"] == 0.001
    assert table["tiers"]["medium"]["configured"] is False


def test_estimate_cost_uses_input_and_output_prices():
    settings = _settings()
    # 1000 输入 + 500 输出 = 1.0*0.001 + 0.5*0.002 = 0.002
    assert estimate_cost(settings, "strong", 1000, 500) == 0.002
    assert estimate_cost(settings, "strong", 0, 0) == 0.0
    # 未配置单价 → 0（不回退到任何内置价格）
    assert estimate_cost(settings, "medium", 10_000, 10_000) == 0.0


def test_estimate_cost_ignores_negative_tokens():
    settings = _settings()
    assert estimate_cost(settings, "strong", -100, -100) == 0.0


def test_cost_details_split_and_total():
    settings = _settings()
    details = cost_details(settings, "strong", 2000, 1000)
    assert details["input"] == 0.002
    assert details["output"] == 0.002
    assert details["total"] == 0.004
    assert cost_details(settings, "medium", 1000, 1000) == {}
