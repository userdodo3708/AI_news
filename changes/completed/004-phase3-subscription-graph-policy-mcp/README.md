# 004 三期：订阅、图谱、政策信源与 MCP（phase3-subscription-graph-policy-mcp）

- 状态：✅ 已完成（核心范围）
- 日期：2026-12-16
- 关联：`plans/archive/phase-03-subscription-graph-policy-mcp.md`、`docs/requirements/v3.0.md`、`docs/changes/005-subscriptions-notifications.md`

## Proposal

三期目标：订阅追踪与通知、知识图谱页面、政策类信源、MCP 扩展、部署运维手册。

## Design

- 订阅：`services/subscriptions.py`（四类匹配、`min_score`、频率闸门、去重、SMTP、Webhook HMAC + 重试）、Beat 600s/120s、API 与前端 `/subscriptions`、`/notifications`。
- 图谱：`/api/v1/graph`（1~2 跳）、`/entities/{id}`、`/entities/{id}/relations`；前端 `/graph`（ECharts force）、`/entities/[id]`。
- 政策信源：`seed_sources.py --include-policy`（EU AI Act / NIST / 网信办）、健康检查 3/3 ok、18 源启用。
- MCP：`app/mcp/server.py` 5 个只读工具；`scripts/run_mcp_server.py` 多传输 + `--selftest`。
- 运维：`docs/development/deployment.md`（原 `docs/DEPLOYMENT.md`）。

## Tasks

| 任务 | 状态 |
|---|---|
| 订阅匹配/通知投递与调度 | ✅ |
| 图谱 API 与前端页面 | ✅ |
| 政策信源接入与健康检查 | ✅ |
| MCP Server 与自检 | ✅ |
| 部署与运维手册 | ✅ |
| Embedding 重建脚本 | ✅（更早完成，三期验收引用） |

## Test Plan / 结果

- 181 passed（168 单元 + 13 DB，当时）；ruff、前端 14 路由构建通过。
- 实库验收：`/subscriptions/run` `matched=2/created=2/sent=2`；Webhook 500 重试计数；政策源直采各 2 条 success；MCP `--selftest` 5/5 OK。
- 订阅去重、签名、归属隔离（归属隔离 2026-12-17 认证落地后加固）。

## 遗留

- 订阅命中触发定向 `knowledge.reconcile`（TD-D24）；政策源解析校准由 007 完成；认证/RBAC 与生产安全由 005/006 完成。
