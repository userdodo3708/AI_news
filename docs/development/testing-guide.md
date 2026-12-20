# 测试指南（Testing Guide）

> 测试策略与回归清单见 [docs/testing/](../testing/)；本文件偏「怎么跑、怎么补测试」。

## 1. 测试分层与位置

| 层 | 位置 | 说明 |
|---|---|---|
| 单元测试 | `backend/tests/unit/test_*.py` | 纯函数、解析器、权限、评分、热度、评估指标、MCP、健康检查等；默认执行 |
| DB 集成测试 | `backend/tests/integration/test_*_db.py` | 标记 `@pytest.mark.db`，默认跳过；需 `RUN_DB_TESTS=1` + 真实 PostgreSQL |
| 信源验收样本 | `backend/tests/fixtures/sources/` | 18 个信源最小样本（RSS/Atom/JSON/HTML，含 GBK、分页、JS 壳页） |
| 前端检查 | `frontend` | `npm run typecheck` + `npm run build`（当前无前端单测框架） |
| 评估回归 | `backend/scripts/eval_regression.py` | 六类任务（qa/summary/classification/entity_extraction/dedup/importance_rank），写 `eval_cases`/`eval_results`，支持 `--compare` 与门禁 |
| 真实模型 E2E | `backend/scripts/smoke_*.py` | `smoke_llm.py`、`smoke_analyst.py`、`smoke_langfuse.py`，手工/可选 CI 触发 |

当前基线（2026-12-20）：**350 passed（322 单元 + 28 DB 集成）**，ruff 通过，前端 typecheck/build 通过，CI run `50065857290` 常规 4 job success。

## 2. 常用命令

```bash
# 单元（不含 DB）
cd backend
.venv/Scripts/python.exe -m pytest -q -m "not db"

# 全量（含 DB 集成）
RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe -m pytest -q

# 代码检查
.venv/Scripts/python.exe -m ruff check app scripts tests

# 评估回归与门禁
.venv/Scripts/python.exe scripts/eval_regression.py --seed --limit 9
.venv/Scripts/python.exe scripts/eval_regression.py --compare --fail-on-regression --max-regression 0.05

# 标注工作流
.venv/Scripts/python.exe scripts/eval_labels.py --export eval-worksheet.jsonl --with-predictions
.venv/Scripts/python.exe scripts/eval_labels.py --summary

# 阈值校准（先 dry-run，人工确认后再改默认值）
.venv/Scripts/python.exe scripts/calibrate_thresholds.py --dry-run

# 性能统计
.venv/Scripts/python.exe scripts/perf_report.py --days 14

# 安全自检
.venv/Scripts/python.exe scripts/security_check.py --database-url "postgresql+psycopg://airadar@<pwd>@localhost:5432/airadar"

# 前端
cd ../frontend
npm run typecheck
npm run build
```

## 3. 新增测试要求

- 新功能：至少 1 个单元测试覆盖核心分支；涉及 DB 写入/约束的加到 `tests/integration` 并标记 `db`。
- 新信源：在 `fixtures/sources/` 添加样本，并在 `test_source_fixtures.py` 增加解析断言。
- 新 API：在对应集成测试增加 200/401/403/404 用例与响应结构断言。
- 新 Agent/工具：补权限与终止条件测试（参考 `test_runtime_loop.py`、`test_orchestrator.py`）。
- 固定外部依赖：LLM/Embedding 用 `tests/fakes.py` 的 fake 实现，禁止测试依赖真实网络或密钥。
- 测试数据：使用唯一前缀/独立事务或清理，避免污染本地库；不写死本机路径。

## 4. 何时必须跑回归

- 更换 LLM 模型、Embedding 模型、提示词版本 → 跑 `eval_regression.py`（`--judge` 可选真实 LLM 判定）并 `--compare`。
- 调整评分权重/阈值、热度系数、L4/事件阈值、模型单价 → 跑相关单测 + 评估 + `calibrate_thresholds.py`（涉及阈值）；更新版本号。
- 修改认证/角色/订阅归属 → 必须覆盖 401/403 矩阵（`test_auth.py`）。
- 修改采集解析 → 必须跑 `test_source_fixtures.py` 与 `test_collector.py`；改站点选择器时同步样本。
- 每次改造的回归项登记到 [docs/testing/regression.md](../testing/regression.md)。

## 5. 注意事项

- Windows 控制台默认 GBK，脚本输出中文/emoji 时可设 `PYTHONIOENCODING=utf-8`。
- DB 集成测试依赖本地/CI 的 pgvector 实例；数据库初始化用 `schema.sql`（CI 方式）或 `alembic upgrade head`。
- 评估结果中 `label_source=baseline/model` 仅作产出基线，不得对外宣称准确率；人工金标用 `eval_labels.py --promote`。
- 真实模型冒烟需 `.env` 配置三档 LLM；不把密钥写入仓库或 `ci.yml` 明文。
