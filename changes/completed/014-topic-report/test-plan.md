# 014 Test Plan

- 单元：`tests/unit/test_report_insights.py`（专题渲染章节/时间线顺序/编辑摘要引用/空报告/默认周期）；`tests/unit/test_orchestrator.py`（专题 goal 识别与 params）。
- 集成：`tests/integration/test_topic_report_db.py`
  - FakeLLM 返回合法 `[1][2]` 编辑摘要 → `editorial_method=llm`，正文含编辑摘要/时间线/对比，`report_citations` 1..2，`agent_steps` 含 `topic_editorial` 与 `generate_report`；
  - LLM 不可用 → `editorial_method=template`，模板摘要含 `[1]`，引用 2 条。
- 前端：`npm run typecheck && npm run build`。
- 回归：全量 pytest + ruff。

## 执行记录（2026-12-20）

- `ruff check app scripts tests`：All checks passed
- `pytest -q -m "not db"`：322 passed, 28 deselected
- `RUN_DB_TESTS=1 DATABASE_URL=postgresql+psycopg://airadar@localhost:5432/airadar pytest -q`：350 passed
- 前端 `npm run typecheck` + `npm run build`：通过
