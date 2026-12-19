# ADR-005：三档模型路由、token 预算与成本单价版本化

- 状态：Accepted（定价 2026-12-17 补充 `pricing_v2`）
- 日期：2026-12-14；修订 2026-12-17
- 关联：NFR-COST-01~04、关键设计决策 4、Q2、TD-09

## 背景

全量内容直接走强模型成本不可控；不同任务对推理质量要求差异大（粗筛 vs 周报/趋势解读）。项目约束要求低价值内容走小模型粗筛、仅高分进入深度分析；每次任务设置 token 预算与最大步数；成本需可观测。

## 决策

1. **三档模型配置化**：`LLM_SMALL_*` / `LLM_MEDIUM_*` / `LLM_STRONG_*`（provider、model、api_key、base_url），支持 OpenAI 兼容/Anthropic/Ollama/DeepSeek；代码不写死模型名。
2. **任务路由**：
   - small：粗筛、基础摘要；
   - medium：深度分析（分类/摘要/实体关系/评分）；
   - strong：Orchestrator 规划、趋势解读、报告、单条解读、问答、事实核查。
3. **预算与步数**：`agent_runs.token_budget`（默认 60k，可覆盖）、`agent_runs.max_steps`；Runtime 对预算/步数做硬检查（`BudgetExceeded` / `MaxStepsExceeded`）；Orchestrator 6 / Worker 12 / Collector 20 步默认值。
4. **成本计量**：`LLMResponse` 带 `tokens_in/out/cost_usd`；`pricing.py` 维护三档输入/输出单价（USD/1K tokens），`PRICING_VERSION=pricing_v2`；`recorder.record_step` 将成本累加到 `agent_runs.cost_usd`；Langfuse 上报 `cost_details`；`GET /api/v1/meta/pricing` 可核对。
5. **单价口径**：当前按 DeepSeek `deepseek-flash` 官网峰值 + 缓存未命中价（输入 0.0003、输出 0.0012 USD/1K）保守估算，实际费用 ≤ 估算值；未区分缓存命中/峰谷为已知近似（TD-09 余项）。

## 影响

- 成本数据可用于评估单篇成本与路线优化；但单篇 token 预算目前不是中断级硬限制（软门限）。
- 更换模型/单价需要递增 `PRICING_VERSION`（若口径变化）并跑评估回归。

## 验证

`tests/unit/test_pricing.py`、`test_llm_client.py`、`test_runtime_loop.py`、`test_observability.py`。
