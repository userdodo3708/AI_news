# 011 订阅命中触发定向知识复核（TD-D24）

- 关联：`/changes/completed/010-subscription-targeted-reconcile/`；阶段 4 任务 #8（P2）；FR-SUB-03、FR-KB-04；plans/backlog.md TD-D24（关闭）
- 时间：2026-12-20

## 背景与目标

订阅匹配能对命中的近期文章创建通知，但知识条目的 superseded / disputed / 过期复核原本只在 Knowledge Agent 常规轮次（每 30 分钟 ingest、每日 03:00 reconcile）执行。订阅对象出现重大变化时，知识更新滞后一个调度周期。本次在「新通知创建」时投递轻量定向 `knowledge.reconcile` 任务，缩短更新延迟，同时保持既有运行审计与幂等。

## 技术方案

1. **目标传递**（`app/agents/orchestrator.py`）：
   - `build_reconcile_goal(article_ids, entity_ids, topic_ids)` 生成确定性目标文本：`知识定向复核 reconcile article_ids=… entity_ids=… topic_ids=…`（去重、仅正整数、每类上限 20）；
   - `extract_reconcile_params(goal)` 反向解析为 `params`（含 `targeted=True`）；
   - `build_plan("knowledge", goal)`：命中 `reconcile`/`复核`/`过期`/`归一` 时 action=`reconcile` 并携带解析出的 params；原有全量 goal 行为不变。
2. **订阅匹配侧**（`app/services/subscriptions.py`）：
   - `match_and_notify(..., reconcile_trigger: Callable[[dict], Any] | None = None)`；
   - 仅在本轮 `created > 0` 时收集目标：命中文章 ID、entity/topic 订阅目标 ID、以及命中文章关联的实体/主题 ID，各上限 20；
   - `db.commit()` 后调用回调；回调异常写 warning 并记录 `reconcile.error`，不影响匹配与通知创建；
   - 返回结构新增 `reconcile: {triggered, article_ids, entity_ids, topic_ids, result?}`（向后兼容）；
   - 不传回调时完全保持旧行为，服务层不依赖 Celery/Redis。
3. **任务与注入**（`app/workers/tasks/knowledge.py`、`tasks/subscriptions.py`、`api/v1/subscriptions.py`）：
   - 新增 Celery 任务 `app.workers.tasks.knowledge.reconcile_targets(article_ids, entity_ids, topic_ids)`，以 `trigger_type="subscription"` 经 `execute_goal` → Orchestrator → LangGraph → Knowledge Agent 执行；
   - `enqueue_targeted_reconcile(payload)` 投递 `.delay(...)`；
   - Beat 任务 `match_subscriptions` 与 `POST /api/v1/subscriptions/run` 注入该回调。
4. **Knowledge Agent 定向复核**（`app/agents/knowledge.py`）：
   - 抽取 `_ingest` 批量逻辑为 `_ingest_batch(ctx, articles)`（原 `_ingest` 行为不变）；
   - `_reconcile(ctx)` 在 params 含目标时进入定向模式：
     1. `_target_articles`：优先显式 `article_ids`；否则按目标实体/主题取近期（≥7 天窗口）且 `final_score ≥ knowledge_min_score` 的已分析文章，上限 20；
     2. 汇总目标文档的实体/主题 ID；
     3. 有目标文档时调用 `_ingest_batch`（事件归并、主题关联、知识写入/冲突判定、实体归一，全部幂等）；
     4. 仅对目标实体/主题范围内 `status=active` 且 `valid_to < now` 的知识条目标记 `outdated`；范围内为空时不误伤范围外条目；
     5. 目标实体做归一合并；
     6. 写 `agent_steps`（`tool_name=reconcile_targets`，输入/输出计数），返回 `{mode:"targeted", articles, expired_knowledge, entities_merged, ingest}`。
   - 无目标参数时保持原全量 reconcile（过期全部 + 最多 500 实体合并，返回 `mode:"full"`）。
   - 未新增 Langfuse span/event（遵守 NFR-OBS-02；沿用运行根 trace 与 `agent_steps`）。

## 影响分析

- 数据库：无 schema/迁移变更。
- API：`POST /api/v1/subscriptions/run` 返回的 `match` 新增 `reconcile` 字段（增量、向后兼容）。
- Celery：knowledge 队列新增 `reconcile_targets` 任务；无新增 Beat 项。
- Orchestrator：knowledge 模板支持定向参数；原 goal 文本不受影响。
- 成本：仅处理命中文档；冲突判定沿用既有中档模型条件与预算/步数上限。
- 风险控制：仅新通知触发（去重后不再触发）；目标数量上限 20；回调异常不影响匹配。

## 验证证据

- 单元 `tests/unit/test_orchestrator.py` 新增 2 个测试函数：goal 往返/模板 params/非法 ID 过滤/上限 20。
- 集成 `tests/integration/test_phase3_db.py` 新增 3 个测试函数：新通知触发一次且携带目标、重复轮次不触发、回调异常不破坏匹配、未注入回调保持旧行为。
- 集成 `tests/integration/test_reconcile_targets_db.py`：定向 reconcile 让未入库文章生成事件与带引用知识条目、范围内过期条目变 outdated、范围外过期条目不变、写入 `reconcile_targets` 审计步骤、重跑幂等不重复创建。
- 全量回归：`ruff` 通过、`pytest` **333 passed**（310 单元 + 23 DB 集成）。

## 遗留

- `notifications` 表仍无 payload/type 持久化字段（当前离线拼装，维持既有设计）。
- 通知 payload/type 持久化、用户级静音时段仍为后续评估项。
