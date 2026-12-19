# 功能需求：运行时、API、前端与质量校验

## 1. 运行时与 Agent（FR-RUN-01~03）

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-RUN-01 | Orchestrator 意图识别、任务规划、依赖分析与调度（含复合任务 DAG） | ✅ | `app/agents/orchestrator.py`：collect/analyze/knowledge/trend/report/qa/track/composite 模板优先，未命中用强模型 + 只读工具生成计划；Pydantic 校验与防环 |
| FR-RUN-02 | 专业 Agent 与共享 Runtime（Agent Loop、工具权限、重试、上下文压缩） | ✅ | `app/runtime/{loop,tools,context,recorder,errors}.py`；`app/agents/` 七个 Agent + Registry |
| FR-RUN-03 | 断点恢复与人工抽检中断 | 🟡 | LangGraph `plan → execute → human_review → finalize`、PostgresSaver、`interrupt`、`agent_runs.checkpoint`；失败节点按新线程重跑（跨进程 resume 联调待补） |

## 2. FastAPI 接口（FR-API-01~08）

| ID | 需求 | 状态 | 路由 |
|---|---|---|---|
| FR-API-01 | 任务接口 | ✅ | `/api/v1/runs`（POST/GET/详情/steps/cancel/resume/stream） |
| FR-API-02 | 资讯接口 | ✅ | `/api/v1/articles`、`/articles/recommended`、`/articles/{id}`、`/interp…` |
| FR-API-03 | 检索与问答 | ✅ | `POST /api/v1/search`、`POST /api/v1/qa` |
| FR-API-04 | 知识库/实体/主题/图谱 | ✅ | `/api/v1/knowledge`、`/entities*`、`/topics*`、`/graph` |
| FR-API-05 | 趋势接口 | ✅ | `/api/v1/trends/{overview,signals,metrics/topics,metrics/entities}` |
| FR-API-06 | 报告、订阅、通知接口 | ✅ | `/api/v1/reports`、`/subscriptions`、`/notifications` |
| FR-API-07 | 信源管理、采集、人工审核、评估接口 | 🟡 | `/sources`、`/reviews` 已实现；评估管理 API 未实现（脚本方式运行 `eval_regression.py`） |
| FR-API-08 | 认证与健康检查 | ✅ | `/healthz`、`/readyz`、`/api/v1/auth/login|refresh`、`/api/v1/me` |

接口明细见 [api/interfaces/](../../api/interfaces/) 与 [api/overview.md](../../api/overview.md)。

## 3. 前端页面（FR-FE-01~10）

10 个需求全部 ✅；实际路由 16 条（含首页、登录、详情页）：

`/`、`/login`、`/articles`、`/articles/[id]`、`/qa`、`/reports`、`/reports/[id]`、`/sources`、`/runs`、`/reviews`、`/trends`、`/knowledge`、`/graph`、`/entities/[id]`、`/subscriptions`、`/notifications`。

技术：Next.js 15 App Router + React 19 + TypeScript + Ant Design 5 + TanStack Query + ECharts。

## 4. 质量校验 Review Layer（FR-QA-01~04）

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-QA-01 | 事实校验 | ✅ | `ReviewerAgent` 规则 + LLM `fact_check`（每份报告抽样句子上限 6） |
| FR-QA-02 | 引用核查 | ✅ | 引用存在性、编号连续、证据片段匹配、知识引用非空 |
| FR-QA-03 | 人工抽检 | ✅ | `/reviews/pending`、`POST /reviews`；`reviews.reviewer_type='human'`、`reviewer_id`；默认每日抽检 10 篇 |
| FR-QA-04 | 去重校验 | ✅ | 重复文章/事件/知识条目检测（`dedup_check`） |
