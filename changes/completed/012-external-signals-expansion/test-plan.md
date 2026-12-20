# 012 Test Plan

- 单元：`pytest -q tests/unit/test_external_signals.py`（新增 HF/Reddit URL 解析用例）。
- 集成：`pytest -q tests/integration/test_phase2_db.py::test_capture_external_signals_huggingface_and_reddit`（MockTransport：HF likes/downloads、Reddit score/comments、第二轮 skipped_recent）。
- 迁移：`alembic upgrade head` 到 `0004_reddit_comments`。
- 回归：全量 pytest + ruff。

## 执行记录（2026-12-20）

- `ruff check app scripts tests`：All checks passed
- `pytest -q -m "not db"`：322 passed, 28 deselected
- `RUN_DB_TESTS=1 DATABASE_URL=postgresql+psycopg://airadar@localhost:5432/airadar pytest -q`：350 passed
- 前端 `npm run typecheck` + `npm run build`：通过
