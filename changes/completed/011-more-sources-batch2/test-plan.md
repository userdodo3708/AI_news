# 011 Test Plan

- 健康检查：`python scripts/source_healthcheck.py --include-batch2 --only google_research_blog,microsoft_research_blog,qwen_blog,the_verge_ai,mit_tech_review_ai,latent_space,lilianweng_blog --output ../docs/source-health-report-batch2.json` → 7 ok / 0 degraded / 0 blocked / 0 broken。
- 解析样本：`pytest -q tests/unit/test_source_fixtures.py`（新增 7 个参数化 RSS 用例）。
- 种子：`seed_sources.py --include-batch2 --dry-run` 共 22 个信源；`--include-batch2 --update-existing --enable-from-report ../docs/source-health-report-batch2.json` 新增 7、更新 15。
- 本地库校验：7 个 `seed_key` 均存在且 `enabled=true`。

## 执行记录（2026-12-20）

- `ruff check app scripts tests`：All checks passed
- `pytest -q -m "not db"`：322 passed, 28 deselected
- `RUN_DB_TESTS=1 DATABASE_URL=postgresql+psycopg://airadar@localhost:5432/airadar pytest -q`：350 passed
- 前端 `npm run typecheck` + `npm run build`：通过
