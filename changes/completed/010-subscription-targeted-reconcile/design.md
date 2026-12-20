# 010 订阅命中触发定向知识复核 — Design

## 1. 方案

### 1.1 订阅匹配侧（`app/services/subscriptions.py`）

- `match_and_notify(..., reconcile_trigger: Callable[[dict], Any] | None = None)`：
  - 在创建新通知的循环中收集目标：`article_ids`（命中文章）、`entity_ids`（entity 订阅的 `entity_id` + 文章关联实体）、`topic_ids`（topic 订阅的 `topic_id` + 文章关联主题），各限制 20 个；
  - `db.commit()` 后，仅当 `created > 0` 且传入 `reconcile_trigger` 时调用回调（异常仅记录 warning，不影响匹配结果）；
  - 返回值新增 `reconcile: {triggered, article_ids, entity_ids, topic_ids, result?}`（保持原有字段兼容）。
- 未传回调时（单测/直接调用）不触发任何外部依赖。
- Celery 任务 `match_subscriptions` 与 API `POST /subscriptions/run` 注入 `enqueue_targeted_reconcile`。

### 1.2 队列任务与编排（`app/workers/tasks/knowledge.py`、`app/agents/orchestrator.py`）

- 新增 Celery 任务 `app.workers.tasks.knowledge.reconcile_targets(article_ids, entity_ids, topic_ids)`：用 `build_reconcile_goal(...)` 生成目标文本，调用 `execute_goal(goal, trigger_type="subscription")` 走既有运行链路。
- `build_reconcile_goal` 生成形如 `知识定向复核 reconcile article_ids=1,2 entity_ids=3 topic_ids=4` 的目标；`extract_reconcile_params(goal)` 反向解析为参数字典。
- `build_plan("knowledge", goal)`：命中 `reconcile`/`复核`/`过期`/`归一` 时 action=`reconcile`，params 由 `extract_reconcile_params` 提供；`detect_intent` 维持「知识」→ `knowledge`。
- `enqueue_targeted_reconcile(payload)` 投递 `.delay(...)`，返回 `{queued, task_id}`。

### 1.3 Knowledge Agent 定向复核（`app/agents/knowledge.py`）

- 将 `_ingest` 的批量处理逻辑抽为 `_ingest_batch(ctx, articles)`，`_ingest` 仅负责选文后调用，行为不变。
- `_reconcile(ctx)`：
  - 参数含 `article_ids` / `entity_ids` / `topic_ids`（或 `targeted=True`）时进入定向模式：
    1. 解析目标文档：优先显式 `article_ids`；否则取与目标实体/主题关联、近期且 `final_score ≥ knowledge_min_score` 的已分析文章（上限 20）；
    2. 汇总目标文档的实体/主题 id 补入目标集合；
    3. 有目标文档时调用 `_ingest_batch`（复用事件归并/主题/知识写入/冲突判定与实体归一，全部幂等）；
    4. 仅对目标实体/主题范围内 `status=active` 且 `valid_to < now` 的知识条目标记 `outdated`；
    5. 目标实体集合执行实体归一合并；
    6. 写一条 `agent_steps`（`tool_name=reconcile_targets`）记录输入计数与结果，返回 `mode=targeted` 摘要。
  - 无目标参数时保持原全量行为（过期全部 + 最多 500 实体合并）。
- 不新增 Langfuse span/event（沿用既有 `agent_steps` 与运行根 trace）。

## 2. 影响分析

| 维度 | 影响 |
|---|---|
| 数据库 | 无 schema 变更；更新事件/主题/知识/实体等既有表 |
| API | `POST /subscriptions/run` 注入回调；返回结构新增 `reconcile` 字段（向后兼容） |
| Celery | knowledge 队列新增 `reconcile_targets` 任务；无新 Beat 项 |
| Orchestrator | knowledge 模板解析 reconcile params；原 goal 文本仍兼容 |
| 成本 | 定向复核只处理命中文档；冲突判定仅在满足既有条件时调用中档模型，受预算/步数约束 |
| 安全/合规 | 复用现有证据/引用/待证实规则，无新增写库路径 |
| 风险 | 订阅高频命中时可能创建多次轻量运行 → 仅新通知触发（去重后不再触发），且目标数有上限 |

## 3. 兼容/回滚

- 回调可选：不注入时行为与旧版一致；解析函数对无参数 goal 返回空 dict。
- 回滚可移除 worker/API 的回调注入，任务与 Agent 定向分支保留不影响旧路径。
