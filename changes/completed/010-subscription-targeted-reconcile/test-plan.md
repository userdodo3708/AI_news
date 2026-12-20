# 010 订阅命中触发定向知识复核 — Test Plan

## 单元

- `test_orchestrator.py` 新增：
  - `build_reconcile_goal([1,2],[3],[4])` 与 `extract_reconcile_params` 往返；
  - `build_plan("knowledge", goal)` 产生 `knowledge.reconcile` 且 `params` 含 `article_ids/entity_ids/topic_ids`；
  - 无参数旧的 reconcile goal 仍返回 `reconcile` 且无 target 参数。
- `test_subscriptions_utils.py` 或新文件：
  - `match_and_notify` 新通知时调用注入回调一次，payload 包含 `article_ids` 与订阅目标 `topic_id/entity_id`；
  - 重复轮次 `created=0` 时不触发回调；
  - 回调抛异常时匹配结果不受影响且返回 `reconcile.error`；
  - 不传回调时 `reconcile.triggered=False`。

## DB 集成（`tests/integration/test_phase3_db.py` 或新文件）

- 定向 reconcile：
  - 创建未入库文章 + 实体 + 主题 + 过期 active 知识条目；
  - 调 `KnowledgeAgent.run(ctx, action="reconcile")`，params 含 `article_ids/entity_ids/topic_ids`；
  - 断言：`mode=targeted`、文章写入 `event_id`、生成含 citation 的知识条目（分数 ≥75）、过期条目标记 `outdated`、`agent_steps` 存在 `reconcile_targets` 记录；重复执行幂等（不重复创建知识条目）。
- 订阅触发联动：
  - `match_and_notify(..., reconcile_trigger=captured.append)` 首轮触发并携带目标，第二轮不再触发。

## 回归

- 后端 `ruff check app scripts tests`、`pytest -q -m "not db"`、DB 集成（本地 PG）。
- `docs/testing/regression.md` 勾选 1.3 / 1.5 / 1.6。

## 执行记录（2026-12-20）

| 项 | 命令 | 结果 |
|---|---|---|
| ruff | `.venv/Scripts/python.exe -m ruff check app scripts tests` | All checks passed |
| 单元测试 | `.venv/Scripts/python.exe -m pytest -q -m "not db"` | 310 passed, 23 deselected（含 orchestrator 新增 2 例） |
| 集成测试（相关） | `RUN_DB_TESTS=1 ... pytest -q tests/integration/test_phase3_db.py tests/integration/test_reconcile_targets_db.py` | 全绿（phase3 新增 3 例 + 定向复核 1 例） |
| 全量测试（含 DB） | `RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" pytest -q` | 333 passed |
| 实库验证 | 定向复核测试：目标文档写入事件与带 citation 知识条目、范围外过期条目不变、`reconcile_targets` 审计步骤、重跑幂等 | 通过 |
