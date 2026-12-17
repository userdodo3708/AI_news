"""模型单价表与 token 成本估算（TD-09 / NFR-COST-04）。

单价以 `USD / 1K tokens` 配置在环境变量中，按模型档位（small/medium/strong）区分输入与输出：

    LLM_SMALL_INPUT_PRICE_PER_1K=0.0003
    LLM_SMALL_OUTPUT_PRICE_PER_1K=0.0012

参考 DeepSeek API 文档（deepseek-flash，2026-12 核对）：输入（缓存未命中）峰值
$0.3/1M、非峰值 $0.15/1M；输出峰值 $1.2/1M、非峰值 $0.6/1M；缓存命中峰值
$0.006/1M。当前实现不区分缓存命中与峰谷，默认按“峰值 + 缓存未命中”保守计价，
估算值是实际费用的上限。

- 单价为 0 表示未配置：成本记为 0（不回退到任何内置价格，避免误导）。
- 计算结果写入 `agent_runs.cost_usd`，并通过 Langfuse generation 的 `cost_details` 上报。
- 版本号 `PRICING_VERSION` 随配置一起暴露在 `/api/v1/meta/pricing`，换价时递增便于对比成本。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.config import LLMTier, Settings

PRICING_VERSION = "pricing_v1"


@dataclass(frozen=True)
class TierPrice:
    """单档模型的每 1K token 单价（USD）。"""

    input_per_1k: float = 0.0
    output_per_1k: float = 0.0

    @property
    def configured(self) -> bool:
        return self.input_per_1k > 0 or self.output_per_1k > 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "input_per_1k": round(self.input_per_1k, 8),
            "output_per_1k": round(self.output_per_1k, 8),
            "configured": self.configured,
        }


def tier_price(settings: Settings, tier: LLMTier) -> TierPrice:
    return TierPrice(
        input_per_1k=float(getattr(settings, f"llm_{tier}_input_price_per_1k") or 0.0),
        output_per_1k=float(getattr(settings, f"llm_{tier}_output_price_per_1k") or 0.0),
    )


def pricing_table(settings: Settings) -> dict[str, Any]:
    """返回完整单价表（用于元信息接口与文档核对）。"""
    return {
        "version": settings.pricing_version or PRICING_VERSION,
        "unit": "usd_per_1k_tokens",
        "tiers": {tier: tier_price(settings, tier).as_dict() for tier in ("small", "medium", "strong")},
    }


def estimate_cost(settings: Settings, tier: LLMTier, tokens_in: int, tokens_out: int) -> float:
    """按档位单价估算单次调用成本（USD，保留 6 位小数）。"""
    price = tier_price(settings, tier)
    if not price.configured:
        return 0.0
    cost = (max(int(tokens_in or 0), 0) / 1000.0) * price.input_per_1k + (
        max(int(tokens_out or 0), 0) / 1000.0
    ) * price.output_per_1k
    return round(cost, 6)


def cost_details(settings: Settings, tier: LLMTier, tokens_in: int, tokens_out: int) -> dict[str, float]:
    """拆分输入/输出成本，供 Langfuse `cost_details` 上报。"""
    price = tier_price(settings, tier)
    if not price.configured:
        return {}
    input_cost = round((max(int(tokens_in or 0), 0) / 1000.0) * price.input_per_1k, 6)
    output_cost = round((max(int(tokens_out or 0), 0) / 1000.0) * price.output_per_1k, 6)
    return {"input": input_cost, "output": output_cost, "total": round(input_cost + output_cost, 6)}
