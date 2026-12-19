# 006 成本定价与上线前收口（cost-pricing-and-release-hardening）

- 状态：✅ 已完成
- 日期：2026-12-17
- 关联：`docs/changes/007-cost-pricing.md`、`docs/decisions/ADR-005-model-routing-cost.md`、`ADR-011-eval-batch-gate.md`、`ADR-012-production-security-gate.md`；TD-09、TD-D26、TD-10、TD-18、TD-D12

## Proposal

P1 上线前收口：①模型单价表与 `cost_usd`；②默认账号弱密码治理；③评估回归 CI 门禁；④生产 PostgreSQL 密码认证与 secrets 校验。

## Design

- 定价：`services/pricing.py`（`pricing_v2`）、`LLMResponse.cost_usd`、Langfuse `cost_details`、`/meta/pricing`、`agent_runs.cost_usd` 累加。
- 密码：`schema.sql`/Alembic 生产跳过弱密码；`seed_users.py --random`、`create_user.py --update-existing`；生产拒绝弱密码/纯数字/过短。
- 评估门禁：`evaluation.regression_gate` + `eval_regression.py --compare --fail-on-regression --max-regression`（退出码 2）；CI `backend-db` 增加 step。
- 生产安全：`docker-compose.prod.yml`（scram-sha-256 + 必填密码）、`.env.production.example`、`security_checks.py` 启动门、`scripts/security_check.py`。

## Tasks

| 任务 | 状态 |
|---|---|
| 单价表与成本归集 | ✅ |
| 默认账号弱密码治理 | ✅ |
| 评估回归门禁与 CI step | ✅ |
| 生产安全 compose/模板/启动校验 | ✅ |
| CI 托管实跑（run 50058138820） | ✅ |

## Test Plan / 结果

- 269 passed（255 单元 + 14 DB，当时）；ruff、前端 build、基础与生产 compose config 通过。
- `scripts/security_check.py` 实库告警开发默认密码；CI run `50058138820` 4 常规 job success。

## 遗留

- 成本为峰值+缓存未命中上限估算；人工金标与评估扩量由 007 继续；质量基线由 007 完成。
