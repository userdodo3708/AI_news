# 后端架构（FastAPI + Celery + PostgreSQL/pgvector）

## 1. 技术栈

| 层 | 选型 |
|---|---|
| Web | Python 3.12+、FastAPI、Pydantic v2、uvicorn |
| ORM/迁移 | SQLAlchemy 2.x、Alembic、psycopg 3 |
| 向量 | pgvector（`vector(1024)`、HNSW cosine）、pg_trgm |
| Agent 编排 | LangGraph + `langgraph-checkpoint-postgres`（PostgresSaver） |
| LLM | 自定义 `LLMClient`（OpenAI 兼容 / Anthropic / DeepSeek / Ollama），三档路由 |
| Embedding | bge-m3 1024 维：`local_onnx`（默认）/ `tei` / `openai_compatible` / `ollama` |
| 抓取 | httpx、feedparser、trafilatura、Playwright（可选，缺浏览器降级） |
| 异步 | Celery + Redis + Celery Beat |
| 观测 | Langfuse SDK + 本地 `agent_steps` |
| 安全 | PyJWT、argon2-cffi |
| 文档解析 | jieba（分词写入 `article_chunks.tsv`）、BeautifulSoup/lxml 风格选择器（`html_extract.py`） |

## 2. 目录与职责

| 目录 | 职责 | 关键文件 |
|---|---|---|
| `app/main.py` | FastAPI 入口、CORS、`/healthz`、`/readyz`、生产安全启动校验 | `create_app()` |
| `app/core/` | 配置、LLM、Embedding、HTTP 客户端、对象存储、观测、安全、安全检查 | `config.py`、`llm.py`、`embeddings.py`、`observability.py`、`security.py`、`security_checks.py` |
| `app/db/` | 声明式基类、`Vector(1024)` 类型、27 个 ORM 模型、会话工厂 | `models.py`、`session.py`、`base.py` |
| `app/api/v1/` | 12 个路由模块 + `router.py`（含 `/meta/*`） | `runs.py`、`articles.py`、`search.py`、`reports.py`、`reviews.py`、`sources.py`、`knowledge.py`、`entities.py`、`trends.py`、`subscriptions.py`、`auth.py` |
| `app/runtime/` | 单节点 Agent Loop、工具注册表/权限、上下文、步骤记录、错误类型 | `loop.py`、`tools.py`、`context.py`、`recorder.py`、`errors.py` |
| `app/graph/` | LangGraph 图构建、状态定义、检查点 | `builder.py`、`state.py`、`checkpointer.py` |
| `app/agents/` | Orchestrator、Collector、Analyst、Knowledge、Trend、Report、Reviewer + Registry + 计划 schema | `schemas.py`、`registry.py` |
| `app/collectors/` | RSS/HTML/GitHub API/Playwright 适配器、robots、限速、站点选择器、外部信号 | `adapters.py`、`service.py`、`html_extract.py`、`render.py`、`external.py` |
| `app/pipeline/` | URL 规范化、SimHash/多 chunk 判重、分块、jieba 分词、逐字证据校验 | `url.py`、`dedup.py`、`chunking.py`、`tokenizer.py`、`evidence.py` |
| `app/prompts/` | 版本化提示词 | `analyst.py`、`knowledge.py`、`trend.py`、`report.py` |
| `app/services/` | 领域服务 | `search.py`、`scoring.py`、`heat.py`、`trends.py`、`topic_discovery.py`、`subscriptions.py`、`interpretation.py`、`recommendations.py`、`evaluation.py`、`perf.py`、`pricing.py`、`users.py`、`runs.py`、`alerts.py`、`maintenance.py`（快照保留期清理） |
| `app/workers/` | Celery 应用、队列、Beat 调度、任务模块 | `celery_app.py`、`tasks/{orchestration,collect,analyze,knowledge,trend,report,subscriptions,maintenance}.py` |
| `app/mcp/` | MCP Server（5 个只读工具） | `server.py` |
| `backend/scripts/` | 运维与评估脚本（对应规范中的 `scripts/`） | `init_db.py`、`seed_sources.py`、`source_healthcheck.py`、`eval_regression.py`、`security_check.py` 等 |
| `backend/tests/` | 单元与 DB 集成测试（对应规范中的 `tests/`） | `unit/`、`integration/`、`fixtures/sources/` |

## 3. 请求链路约定

- 统一前缀 `/api/v1`；公开读接口居多，写接口/审核/发布/订阅通知/问答按 [security-auth.md](module-design/security-auth.md) 保护。
- 认证：`Authorization: Bearer <access_token>`；401 未认证、403 角色不足。
- 列表接口统一 `limit/offset`（部分 `page/page_size`），返回 `items` + 计数信息。
- 长任务通过 `POST /runs` 异步入队，SSE `/runs/{id}/stream` 推送进度；`/qa?stream=true` 为整段 delta。
- 异常处理：业务错误抛 `HTTPException`；Agent 错误统一 `AgentError` 子类；模型输出错误 `LLMError`。

## 4. 配置与扩展点

- 所有配置在 `app/core/config.py`（pydantic-settings），`.env.example` 为完整模板。
- 版本化参数：`SCORING_VERSION=scoring_v1`、`HEAT_FORMULA_VERSION=heat_v1`、`DETECTOR_VERSION=detector_v1`、`PRICING_VERSION=pricing_v2`。
- 新增 Agent：实现 `run(ctx, action, **kwargs)` → 注册到 `AgentRegistry.default_agent_registry()` → 在 `agents/schemas.py` 的 `AgentName` 加入 → 在 Orchestrator 模板中声明 → 配单测。
- 新增信源：`scripts/seed_sources.py` 配置 → `source_healthcheck.py` 验证 → `tests/fixtures/sources/` 加样本 → `test_source_fixtures.py` 覆盖。
- 新增 API：`app/api/v1/<domain>.py` → `router.py` include → 补接口文档 `docs/api/interfaces/` → 补集成测试。

## 5. 生产启动安全门

`create_app()` 在 `APP_ENV=production` 时调用 `evaluate_settings`，存在 `error` 级问题直接 `RuntimeError` 拒绝启动：`SEC-JWT`（默认/占位/长度 <32）、`SEC-CORS`（`*`）、`SEC-DB`（连接串无密码）、`SEC-WEBHOOK`（配置了 Webhook 但无签名密钥）、`SEC-BOOTSTRAP`（初始密码不合策略）；`SEC-S3` 为 warning。离线检查脚本：`scripts/security_check.py`。
