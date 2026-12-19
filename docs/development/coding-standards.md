# 编码规范（Coding Standards）

## 1. 通用原则

1. **计划驱动**：先读需求/计划/架构文档，未定义事项先登记到 [review-decisions.md](../decisions/review-decisions.md) 或 `/changes/active/` 提交确认，不自行编造。
2. **单一职责**：API 只做参数校验、鉴权、序列化；业务逻辑在 `services/` 或 `agents/`；状态流转在 `graph/`；数据访问在 `db/`。
3. **可回溯**：任何生成类文本（摘要要点、趋势结论、知识、报告、解读）必须携带出处或证据；无出处的数据不写入知识库。
4. **不泄露密钥**：不打印/记录 API Key、JWT、数据库密码、Webhook secret；日志脱敏。
5. **配置化与版本化**：模型名、单价、阈值、权重、版本号放配置或常量并随结果落库；不硬编码环境差异值。

## 2. Python（backend）

- 版本：Python 3.12+；类型注解使用 `from __future__ import annotations`。
- 格式/静态检查：`ruff check app scripts tests`；配置在 `backend/pyproject.toml`：`line-length = 140`、`target-version = "py312"`、规则 `E/F/I/UP/B`（忽略 `B008`）。
- 导入顺序：标准库 → 第三方 → 本地 `app.*`（ruff isort）。
- 命名：模块/函数/变量 `snake_case`，类 `PascalCase`，常量 `UPPER_SNAKE_CASE`；私有辅助函数 `_leading_underscore`。
- 错误：定义并抛出领域异常（`AgentError`、`LLMError`、`AdapterError`、`SubscriptionError`、`SearchError` 等）；不吞异常，不 `except Exception: pass`（埋点失败等可降级处必须 `logger.warning` 并说明）。
- 数据库：参数化查询；事务边界清晰（session 上下文）；不在循环内 N+1 查询可接受时显式注释，否则批量查。
- 依赖：新依赖写入 `backend/pyproject.toml` 对应 extra（`collector/agent/trend/storage/embedding/mcp/dev`），不散落安装。
- 常量：阈值/权重集中在 `services/scoring.py`、`services/heat.py`、`core/config.py`；变更时更新版本号（`scoring_v1`/`heat_v1`/`detector_v1`/`pricing_v2`）。

## 3. 提示词（prompts）

- 放在 `backend/app/prompts/<agent>.py`，命名带版本（如 `report.interpret.v1`）。
- 系统提示词明确：角色、输出 JSON schema、禁止编造、必须引用证据、语言要求。
- 修改提示词视为模型行为变更：**必须**跑 `scripts/eval_regression.py` 对比基线并在变更记录写明结果。

## 4. TypeScript / React（frontend）

- Next.js 15 App Router、React 19、TypeScript 严格模式（`npm run typecheck` 必须通过）。
- 页面组件放 `frontend/src/app/<route>/page.tsx`；共享组件 `src/components/`；请求与类型集中 `src/lib/api.ts`。
- 不裸写 `fetch`；通过 `apiFetch<T>` 获取数据（自动 Bearer 与刷新）。
- 服务端状态用 TanStack Query；变更后 invalidate 相关 query key。
- UI 文案中文；时间统一展示 ISO 或本地格式；原文外链 `target="_blank" rel="noreferrer"`。

## 5. 测试与文档同步

- 新增/修改逻辑必须配单元测试；涉及 DB/事务/迁移补 `tests/integration`（`@pytest.mark.db`）。
- 每个信源至少一份 fixtures（`backend/tests/fixtures/sources/`）。
- 改动对应文档：`docs/changes/`、`/changes/`、必要时 `docs/decisions/`、`docs/api/`、`docs/database/`、`docs/requirements/`。
- 不提交 `.env`、密钥、快照数据、`frontend/.next`、`__pycache__` 等（`.gitignore` 已排除）。

## 6. 提交前自检命令

```bash
cd backend
.venv/Scripts/python.exe -m ruff check app scripts tests
.venv/Scripts/python.exe -m pytest -q -m "not db"

cd ../frontend
npm run typecheck
npm run build
```

含数据库集成：

```bash
cd backend
RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe -m pytest -q
```
