# AI Radar：AI 资讯情报智能体 — 开发约束边界（AGENTS.md）

> 本文件与根目录 `CLAUDE.md` 保持同步（内容必须一致），是所有 Agent / 协作者进入本仓库的必读约束。
> 项目文档中心：[docs/README.md](docs/README.md)；项目入口：[README.md](README.md)；文档结构规范：[docs/architecture/project-structure.md](docs/architecture/project-structure.md)。

---

## 一、项目背景与最终目标

AI Radar 是一个可本地部署的 AI 资讯情报智能体：自动抓取 AI 领域最新资讯（论文、模型发布、开源项目、融资、政策、技术博客），经去重、分类、摘要、实体抽取后沉淀为可检索知识库，并持续产出趋势分析、日报与周报。

最终验收语句：

> 帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报。

Agent 需在真实信源与真实模型下端到端完成整个流程。

架构：**Research Orchestrator + 多个专业 Worker Agent + 共享知识数据层**（Collector / Analyst / Knowledge / Trend / Report / Reviewer + LangGraph 编排 + Runtime Agent Loop）。

---

## 二、上游硬约束（不可违背）

以下约束来自项目上游需求，任何代码、文档或流程改动都必须满足：

1. **Orchestrator 使用模型驱动的 Agent Loop**，外围由 Runtime 管理执行、状态、工具权限和恢复机制。
2. **统一知识数据层**管理资讯、实体、事件与知识状态，专业 Agent 通过工具读取和更新数据。
3. **状态流转由 LangGraph 负责**，Agent Loop 只负责单个节点内的推理与工具调用，二者不重复管理同一份状态。
4. **可回溯**：摘要、要点、趋势结论和知识条目必须可回溯到原文，无出处的内容不得入库。
5. **全文边界**：默认只存摘要与元数据（`sources.store_full_text=false`），原文快照仅内部使用，对外展示附原文链接。
6. **抓取合规**：抓取必须遵守 robots.txt、域名限速与明确的 User-Agent；连续失败的信源自动停用并告警。
7. **成本控制**：低价值内容走小模型粗筛，仅高分内容进入深度分析；每次任务设置 token 预算与最大步数。
8. **待证实规则**：仅有 T3/T4 来源的事件标记为「待证实」，不得直接写入事实类知识条目。
9. **轨迹埋点治理**：关键节点埋点先列出符合 Langfuse 评估的轨迹位置信息 → 人工审核 → 符合条件后并入项目规范；不得先写埋点后补审核。
10. **计划驱动**：项目执行依据计划文档；需要额外信息先进行人工审核，不得自行编造。未定义事项登记到 `docs/decisions/review-decisions.md` 或 `/changes/active/` 走确认。

信源分级：T1 一手 1.0、T2 权威媒体 0.7、T3 社区 0.5、T4 个人博客 0.4；同一事件有 T1 时以 T1 为 canonical；T3 仅作热度信号；不接入 X、微信公众号、付费墙正文。完整清单见 [sources.md](sources.md)。

Embedding：bge-m3，`vector(1024)`；更换模型或维度必须同步修改所有 `vector(1024)` 字段与 HNSW 索引并执行 `backend/scripts/reindex_embeddings.py --all`，同时跑评估回归。

---

## 三、目录与文档职责边界

| 位置 | 放什么 | 更新时机 | 不允许 |
|---|---|---|---|
| `docs/requirements/` | 版本需求（v1.0/v2.0/v3.0…）、功能需求拆分、追踪矩阵 | 需求内容更迭 | 写实现细节、放进度日志 |
| `docs/architecture/` | 架构总览、系统/后端/前端架构、目录规范、模块设计 | 架构或模块边界变化 | 记录一次性排期 |
| `docs/api/` | API 约定与按领域接口文档 | 接口新增/变更/废弃 | 放需求论证 |
| `docs/database/` | 表字典、迁移规范、向量约束 | schema/迁移变化 | 复制整份 SQL 不写说明 |
| `docs/development/` | 编码规范、Git 流程、测试指南、Agent 开发规范、部署运维 | 工程规范/部署变化 | 放历史进度 |
| `docs/testing/` | 测试策略、回归清单、用例与评估说明 | 每次改造补回归项；策略变化 | 放临时调试记录 |
| `docs/decisions/` | ADR + 评审决议 | **仅架构层面改变**才新增/修改 ADR | 普通功能改动也写 ADR |
| `docs/changes/` | 模块/需求改动的设计、影响分析与验证证据（长期沉淀） | 每次模块级/需求级改造 | 替代过程跟踪 |
| `plans/` | 项目开发计划：路线图、当前阶段、active、archive、backlog（技术债） | **开发计划必须录入**；进度/计划/技术债变化时 | 把已完成计划留在 active |
| `changes/` | 增量开发与变更过程记录（`NNN-slug/{proposal,design,tasks,test-plan}.md`） | **每次增量开发与变更必须登记** | 完成后不归档、删除历史 |
| 根 `AGENTS.md` / `CLAUDE.md` | 本约束边界（两份必须同步） | 约束变化时 | 只改一份 |
| 根 `README.md` | 项目入口 + 结构规范 + 文档导航 | 结构/入口变化时 | 与 `project-structure.md` 矛盾 |
| 根 `CHANGELOG.md` | 版本级变更日志 | 版本/重要交付 | 记录碎片提交 |

### 目录结构规范（摘要）

```text
project/
├── AGENTS.md / CLAUDE.md / README.md / CHANGELOG.md
├── schema.sql / sources.md / .env.example / .env.production.example
├── docs/{requirements,architecture,api,database,development,testing,decisions,changes}/
├── plans/{roadmap.md,current-phase.md,backlog.md,active/,archive/}
├── changes/{README.md,active/,completed/,archive/}
├── backend/{app/,alembic/,scripts/,tests/,pyproject.toml,alembic.ini}
├── frontend/{src/,package.json,next.config.ts,tsconfig.json}
└── deploy/{docker-compose.yml,docker-compose.prod.yml,Dockerfile.backend,Dockerfile.frontend}
```

> 规范中的根 `tests/`、`scripts/` 在当前仓库对应 `backend/tests/`、`backend/scripts/`（保持 pytest/导入路径与 CI 不变）；`schema.sql`、`sources.md`、`docs/source-health-report*.json` 保留原位。完整映射见 [docs/architecture/project-structure.md](docs/architecture/project-structure.md)。

---

## 四、代码分层与修改边界

| 层 | 目录 | 允许 | 禁止 |
|---|---|---|---|
| API | `backend/app/api/v1/` | 路由、鉴权依赖、参数校验、序列化、SSE | 复杂业务逻辑、直接拼 SQL、绕过 RBAC |
| 服务 | `backend/app/services/` | 可复用业务逻辑（检索、评分、热度、趋势、订阅、评估、定价、维护清理） | 依赖 FastAPI Request/Response |
| Agent | `backend/app/agents/` | 单节点业务编排、调用 services/runtime | 修改 LangGraph 状态机、重复管理图状态 |
| Runtime | `backend/app/runtime/` | Agent Loop、工具白名单、预算/步数/重试、上下文压缩、步骤审计 | 决定下一个图节点、绕过工具权限 |
| Graph | `backend/app/graph/` | 状态定义、节点编排、检查点、`interrupt` 人工中断 | 写具体业务规则 |
| 采集/流水线 | `backend/app/collectors/`、`app/pipeline/` | 适配器、解析、robots/限速、去重、分块、证据校验 | Collector 调用 LLM 改写事实；绕过 robots/限速 |
| 提示词 | `backend/app/prompts/` | 版本化提示词 | 硬编码密钥、无版本改动提示词 |
| 任务 | `backend/app/workers/` | Celery 配置、任务、Beat 调度 | 复制业务逻辑；破坏幂等键 |
| 数据 | `backend/app/db/` | ORM 模型、会话 | 绕过模型手写改表结构（迁移除外） |
| 核心 | `backend/app/core/` | 配置、LLM/Embedding/存储客户端、安全、观测 | 在代码中硬编码密钥/模型名/单价 |
| 前端 | `frontend/src/` | 页面、组件、`lib/api.ts` 统一请求 | 裸写 `fetch`、以隐藏按钮代替后端鉴权 |

---

## 五、写代码的强制流程

1. **先读**：`docs/requirements/` 相关需求 → `docs/architecture/` 相关模块设计 → `docs/development/coding-standards.md` 与 `agent-development.md` → `plans/current-phase.md`、`plans/backlog.md`。
2. **登记变更**：在 `changes/active/NNN-slug/` 写 `proposal.md`、`design.md`、`tasks.md`、`test-plan.md`（编号递增不复用）。
3. **判定是否架构改动**：涉及模块边界、状态管理、存储/检索方案、知识模型、安全方案、关键依赖 → 新增 `docs/decisions/ADR-NNN-*.md`；否则写 `docs/changes/NNN-*.md`。
4. **实现与测试**：新增逻辑配单元测试；涉及 DB 放 `tests/integration` 并 `@pytest.mark.db`；新信源加 `tests/fixtures/sources/` 样本；LLM/Embedding 用 `tests/fakes.py`，测试不得依赖真实网络/密钥。
5. **回归**：按 `docs/testing/regression.md` 勾选；换模型/提示词/评分/热度/阈值/Embedding 必须跑 `scripts/eval_regression.py --compare`。
6. **同步文档**：需求状态（`docs/requirements/traceability-matrix.md`）、计划/进度（`plans/current-phase.md`、`plans/backlog.md`）、API/数据库/测试文档按改动面更新；`docs/changes/` 写影响分析与验证证据。
7. **归档变更**：完成 → `git mv changes/active/NNN-slug changes/completed/NNN-slug`；废弃 → `changes/archive/` 写原因；更新 `CHANGELOG.md`（版本/重要交付）。

---

## 六、禁止事项（红线）

- 禁止提交 `.env`、`.env.production`、任何 API Key / JWT Secret / 数据库密码 / Webhook 密钥 / 快照数据；不得在日志或 Langfuse 中记录密钥、Cookie、鉴权头。
- 禁止修改 `schema.sql` 或 ORM 模型而不新增 Alembic revision、不更新 `docs/database/`；禁止修改 `0001_baseline.py`。
- 禁止改变 `vector(1024)` 维度或更换 Embedding 模型而不全量重建向量与跑检索评估。
- 禁止让 T3/T4 来源事件（`unverified`）生成事实类知识条目或报告「重点关注」。
- 禁止写入无原文证据的要点/知识/趋势结论/报告引用；禁止无出处回答（无证据应拒答或标注证据不足）。
- 禁止在 Collector 中绕过 robots.txt、域名限速、User-Agent 或自动停用阈值。
- 禁止未经人工审核新增/修改 Langfuse 关键埋点位置（先更新 `docs/architecture/module-design/observability-trace-points.md` 提交审核）。
- 禁止在未定义需求上自行编造参数/规则；需要额外信息时登记待确认事项并等待人工审核。
- 禁止通过删除/跳过/弱化测试、降低回归门禁阈值来让 CI 变绿；门禁调整必须有记录与人工确认。
- 禁止在生产使用开发默认账号密码、PostgreSQL trust 与占位 JWT/Webhook 密钥；生产启动安全门报错必须修复配置，不得绕过代码校验。
- 禁止修改 `docs/decisions/` 中已接受的 ADR 来掩盖行为变化（应新增 ADR 并标记 Superseded）。
- 禁止只改 `AGENTS.md` 或只改 `CLAUDE.md` 其中一份。

---

## 七、常用验证命令

```bash
# 后端静态检查与单元测试
cd backend
.venv/Scripts/python.exe -m ruff check app scripts tests
.venv/Scripts/python.exe -m pytest -q -m "not db"

# 含真实 PostgreSQL 的集成测试
RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe -m pytest -q

# 评估回归与门禁
.venv/Scripts/python.exe scripts/eval_regression.py --compare --fail-on-regression --max-regression 0.05
.venv/Scripts/python.exe scripts/security_check.py

# 前端
cd ../frontend
npm run typecheck
npm run build

# Compose 配置校验
cp .env.example .env
docker compose --env-file .env -f deploy/docker-compose.yml config --quiet
docker compose --env-file .env -f deploy/docker-compose.yml --profile frontend config --quiet
```

当前基线（2026-12-22）：350 passed（322 单元 + 28 DB）、ruff 通过、前端 typecheck/build 通过；CI 最新实跑 run `50943342560`（2026-12-22 手动触发，350 passed + 前端构建 + compose 校验 + `llm-smoke` 真实模型三档通过，5 job 全部 success）。当前计划与下一步见 [plans/current-phase.md](plans/current-phase.md)。

---

## 八、文档路由速查

| 我要做什么 | 去哪里 |
|---|---|
| 了解需求与版本范围 | `docs/requirements/overview.md`、`v1.0.md` / `v2.0.md` / `v3.0.md` |
| 看系统/模块怎么设计 | `docs/architecture/overview.md`、`architecture/module-design/` |
| 新增或修改接口 | `docs/api/overview.md` + `docs/api/interfaces/<domain>.md` |
| 改表/加迁移 | `docs/database/schema.md`、`migrations.md` |
| 写代码/改 Agent/提 PR | `docs/development/coding-standards.md`、`agent-development.md`、`git-workflow.md` |
| 跑测试/补回归 | `docs/development/testing-guide.md`、`docs/testing/test-strategy.md`、`regression.md` |
| 做架构决策 | `docs/decisions/README.md`（ADR 模板） |
| 登记/推进变更 | `changes/README.md`、`changes/active/` |
| 沉淀改动影响分析 | `docs/changes/README.md` |
| 看计划/进度/技术债 | `plans/roadmap.md`、`current-phase.md`、`backlog.md`、`plans/active/` |
| 部署与运维 | `docs/development/deployment.md` |
| 埋点规范 | `docs/architecture/module-design/observability-trace-points.md` |
