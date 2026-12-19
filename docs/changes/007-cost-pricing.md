# 007 模型单价表与 `cost_usd` 口径（TD-09）

- 关联：`/changes/completed/006-cost-pricing-and-release-hardening/`；需求 NFR-COST-04；ADR-005
- 时间：2026-12-17

## 背景与目标

此前 `agent_runs.cost_usd` 恒为 0，无法评估单篇成本。需要按三档模型单价估算每次 LLM 调用的成本并归集到 `agent_runs`、上报 Langfuse、提供查询入口。

## 技术方案

1. `app/services/pricing.py`：`PRICING_VERSION=pricing_v2`；按档位读取 `LLM_<TIER>_INPUT_PRICE_PER_1K` / `OUTPUT_PRICE_PER_1K`（USD/1K tokens）；`estimate_cost`、`cost_details`（供 Langfuse `cost_details`）、`pricing_table`（供 `/meta/pricing`）。
2. `LLMResponse` 增加 `cost_usd`；各记录点（Runtime、Analyst、Knowledge、Trend、Reviewer、Report、QA）将成本传入 `record_step`，由 `recorder.record_step` 累加到 `agent_runs.cost_usd`（注意：`agent_steps` 表不存 `cost_usd`）。
3. Langfuse generation 上报 `cost_details`；`GET /api/v1/meta/pricing` 可核对。
4. 单价配置：`.env`、`.env.example`、`.env.production.example` 写入 DeepSeek `deepseek-flash` 峰值 + 缓存未命中价（输入 0.0003、输出 0.0012 USD/1K），为保守上限估算。

## 影响分析

- 表：`agent_runs.cost_usd numeric(10,4)`（已有列，无需迁移）。
- 配置：`LLM_*_PRICE_PER_1K`、`PRICING_VERSION`。
- 局限性：未区分缓存命中与峰谷时段，实际费用 ≤ 估算；单篇 token 预算非硬中断；不同供应商价格变化需更新 env 并递增 `PRICING_VERSION`。

## 验证证据

- `tests/unit/test_pricing.py` 4 例；`/api/v1/meta/pricing` 实查；Langfuse `cost_details` 上报核对。
- 文档与 `.env.example` 注释一致。

## 遗留

- 精确成本分档（cache hit/miss、峰谷）与预算硬中断、单篇成本统计为后续项（TD-09 余项）。
