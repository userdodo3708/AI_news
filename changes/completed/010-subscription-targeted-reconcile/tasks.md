# 010 订阅命中触发定向知识复核 — Tasks

| # | 任务 | 状态 |
|---|---|---|
| 1 | `app/agents/orchestrator.py`：`build_reconcile_goal` / `extract_reconcile_params`；knowledge 模板携带 params | ✅ |
| 2 | `app/agents/knowledge.py`：抽取 `_ingest_batch`；`_reconcile` 支持定向模式（目标文档 ingests、范围内过期、实体归一、审计） | ✅ |
| 3 | `app/services/subscriptions.py`：`match_and_notify` 收集目标、可注入 `reconcile_trigger`、返回 `reconcile` | ✅ |
| 4 | `app/workers/tasks/knowledge.py`：`reconcile_targets` 任务与 `enqueue_targeted_reconcile` | ✅ |
| 5 | `app/workers/tasks/subscriptions.py` 与 `app/api/v1/subscriptions.py` 注入回调 | ✅ |
| 6 | 单元测试：orchestrator goal 解析/模板 params；订阅触发 payload/去重/异常不影响匹配 | ✅ |
| 7 | 集成测试：定向 reconcile 更新事件/知识/过期状态 + 审计步骤；订阅匹配触发回调 | ✅ |
| 8 | 文档同步：api/subscriptions、module-design/knowledge-agent、subscriptions、requirements/backlog/changes/CHANGELOG | ✅ |
| 9 | 回归并归档 `changes/completed/010-subscription-targeted-reconcile/` | ✅ |

## 风险与依赖

- 不新增 Langfuse 埋点（NFR-OBS-02）。
- 集成测试不依赖 Celery/Redis，使用回调注入与 FakeLLM/FakeEmbedding。
