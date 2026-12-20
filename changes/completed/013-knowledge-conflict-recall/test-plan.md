# 013 Test Plan

- 集成：`pytest -q tests/integration/test_knowledge_conflict_db.py`
  - 第一篇入库生成 active；第二篇标题不同、同实体/主题，FakeEmbeddings 相似度 1.0 + FakeLLM `contradict=true` → 旧条目 `disputed`、新条目 `disputed` 且带 citation、`agent_steps` 含 `conflict_judge` / `conflict_recall`；
  - LLM 不可用时 `knowledge_disputed=0`，两条均 active（保守）。
- 回归：`pytest -q tests/integration/test_phase2_db.py`、全量 pytest + ruff。

## 执行记录（2026-12-20）

- `ruff check app scripts tests`：All checks passed
- `pytest -q -m "not db"`：322 passed, 28 deselected
- `RUN_DB_TESTS=1 DATABASE_URL=postgresql+psycopg://airadar@localhost:5432/airadar pytest -q`：350 passed
- 前端 `npm run typecheck` + `npm run build`：通过
