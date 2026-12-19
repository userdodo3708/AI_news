# 阶段 3：三期（订阅、图谱、政策信源、MCP）与上线前收口（已归档）

- 状态：✅ 核心完成（2026-12-16~17）
- 对应版本需求：[v3.0.md](../../docs/requirements/v3.0.md)
- 原始依据：[implementation-plan-v1.5.md](implementation-plan-v1.5.md) §1.4、§1.8 三期期终评审
- 变更记录：[`changes/completed/004-phase3-subscription-graph-policy-mcp/`](../../changes/completed/004-phase3-subscription-graph-policy-mcp/README.md)、[`005-auth-rbac/`](../../changes/completed/005-auth-rbac/README.md)、[`006-cost-pricing-and-release-hardening/`](../../changes/completed/006-cost-pricing-and-release-hardening/README.md)、[`007-p1-quality-baseline/`](../../changes/completed/007-p1-quality-baseline/README.md)

## 实际交付

- 订阅与通知：四类目标匹配、`min_score`、频率闸门、去重、站内/邮件/Webhook（HMAC + 重试）、前端 `/subscriptions`、`/notifications`。
- 图谱：`/api/v1/graph`、`/entities/{id}`、`/relations`；前端 `/graph`（ECharts force）、`/entities/[id]`。
- 政策信源：EU AI Act、NIST AI、国家网信办；健康检查 3/3 ok；启用 18 源；fixtures 与解析校准。
- MCP Server：5 个只读工具，stdio/sse/streamable-http + `--selftest`。
- 部署运维手册：`docs/development/deployment.md`。
- P1 收口：认证与 RBAC、成本单价与 `cost_usd`、默认密码治理、评估回归 CI 门禁、生产 PG 密码认证与 secrets 校验。
- P1 质量基线：18 源 fixtures/Playwright 降级、评估金标流程、L4 多 chunk 判重、实体向量合并、候选话题发现与阈值校准脚本。
- CI 托管实跑：run `50058138820`、`50065857290`。

## 验收结论

三期 DoD 达成；遗留：订阅驱动知识定向更新（TD-D24）、更多信源、人工金标、性能样本，转入阶段 4。
