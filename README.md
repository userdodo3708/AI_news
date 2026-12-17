# AI Radar：AI 资讯情报智能体

> 自动抓取 AI 领域最新资讯（论文、模型发布、开源项目、融资、政策、技术博客），经去重、分类、摘要、实体抽取后沉淀为可检索知识库，并持续产出趋势分析、日报与周报。
> 最终目标：对 Agent 说「帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报」，Agent 自动完成全流程。

**当前状态（2026-12-17）**：阶段 0~3 功能范围已落地；P1 上线前收口完成认证/RBAC、成本单价表与 `cost_usd`（`pricing_v2`，DeepSeek 峰值价上限估算）、默认账号弱密码治理、评估回归 CI 门禁、生产 PostgreSQL 密码认证与 secrets 校验。测试 269 passed（255 单元 + 14 DB）、ruff 与前端构建通过；启用信源 18 个（15 一期 + 3 政策）；CI 5 个 job 已在 GitHub Actions 实跑通过（run `50058138820`，可选真实模型冒烟待配置 Secrets）。需求完成度 95 行（✅ 75 / 🟡 19 / ⬜ 1）见 [需求追踪矩阵](docs/REQUIREMENT_TRACEABILITY_MATRIX.md)，详细进度见 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 目录

1. [项目介绍](#1-项目介绍)
2. [核心功能](#2-核心功能)
3. [技术栈](#3-技术栈)
4. [系统架构](#4-系统架构)
5. [项目目录](#5-项目目录)
6. [环境要求](#6-环境要求)
7. [安装部署](#7-安装部署)
8. [配置说明](#8-配置说明)
9. [使用示例](#9-使用示例)
10. [核心流程](#10-核心流程)
11. [开发规范](#11-开发规范)
12. [后续规划](#12-后续规划)

---

## 1. 项目介绍

**项目是什么**：一个可本地部署的 AI 资讯情报智能体（Research Orchestrator + 多个专业 Agent + 共享知识数据层），把「多源采集 → 内容理解与评分 → 知识沉淀 → 趋势分析 → 报告生成 → 订阅追踪」串成一条可持续运行的流水线。

**解决什么问题**：

- 资讯源分散且重复转载多，人工筛选成本高、容易漏；
- 大模型生成内容容易脱离原文，缺少可回溯的引用与质量校验；
- 单篇资讯无法回答「本周什么在升温/衰退」，需要以事件为单位的热度与趋势；
- 抓取与深度分析成本高，需要对低价值内容做粗筛与模型路由。

**核心目标**：

- 端到端自动化：一条指令完成采集、入库、趋势分析与周报；
- 可回溯：摘要、要点、趋势结论、知识条目必须能回到原文出处；
- 可运行：Docker Compose 起服务，Celery Beat 定时调度，失败可恢复；
- 可评估：评估集与回归脚本覆盖摘要/分类/实体/去重/检索/排序。

**阶段状态**：

| 阶段 | 状态 | 摘要 |
|---|---|---|
| 阶段 0 工程地基 | ✅ 已完成（CI 实跑、前端容器构建 2 项受环境限制） | 27 张业务表 + Alembic 基线、15 个一期信源、Docker 后端、Next.js 脚手架、LLM/Embedding 冒烟 4/4 |
| 阶段 1 一期 MVP | ✅ 核心完成 | 运行时/编排、Collector、Analyst、混合检索与引用问答、日报/周报、Reviewer、业务 API、前端核心页面、评估集 v1 |
| 阶段 2 二期 | ✅ 核心完成 | Knowledge Agent（事件/主题/知识四状态/实体向量合并）、Trend Agent（外部信号/指标/信号/证据化解读）、周报深化、单条资讯解读与重点推荐、知识库与趋势页、候选话题发现 |
| 阶段 3 三期 | ✅ 核心完成 | 订阅与通知、实体/主题图谱、3 个政策信源（含解析校准）、MCP Server、部署与运维手册 |

---

## 2. 核心功能

| 能力 | 说明 | 主要实现 |
|---|---|---|
| 1. 资讯采集（Collector） | RSS / API / HTML 多源抓取，正文与元数据提取，L1~L4 去重，robots 与限速，失败停用告警 | `app/collectors/`、`app/agents/collector.py` |
| 2. 内容理解与评分（Analyst） | 分类、忠实摘要与要点（逐字证据校验）、实体关系抽取、重要性/新颖度/可信度综合评分、分块向量化 | `app/agents/analyst.py`、`app/prompts/analyst.py` |
| 3. 知识沉淀（Knowledge） | 事件聚类与归并、canonical 来源选择、主题归并、知识条目（active/outdated/superseded/disputed）、待证实规则、实体归一 | `app/agents/knowledge.py` |
| 4. 趋势分析（Trend） | GitHub/HN 外部信号、每日主题/实体热度（`heat_v1`）、新兴/飙升/衰退/共现信号、带证据的强模型解读 | `app/agents/trend.py`、`app/services/trends.py` |
| 5. 报告生成（Report） | 单条资讯解读与重点推荐（证据校验，T3/T4 或待证实不得「重点关注」）、每日简报、每周周报、专题报告，编号引用与 `report_citations`，人工审核后发布 | `app/agents/report.py`、`app/services/interpretation.py`、`app/services/recommendations.py` |
| 6. 订阅追踪（Subscription） | 订阅主题/实体/关键词/信源，分数达标即推送（站内/邮件/Webhook），频率闸门与去重 | `app/services/subscriptions.py` |

**信源与分级**（详见 [sources.md](sources.md)）：

- T1 一手来源权重 1.0、T2 权威媒体 0.7、T3 社区讨论 0.5、T4 个人博客 0.4；同一事件优先以 T1 为主文章，T3 只作热度信号。
- 一期 15 个：arXiv（cs.AI / cs.CL / cs.LG）、Hugging Face Daily Papers、OpenAI、Anthropic、Google DeepMind、Hugging Face Blog、GitHub Releases、GitHub Trending、机器之心、量子位、TechCrunch AI、Hacker News、Simon Willison。
- 三期新增 3 个政策源：欧盟 AI Act、NIST AI、国家网信办（`seed_sources.py --include-policy`）。
- 暂不接入：X（Twitter）、微信公众号、付费墙正文。

---

## 3. 技术栈

| 层级 | 技术选型 | 用途 |
|---|---|---|
| 后端 | Python 3.12+ / FastAPI / SQLAlchemy 2.0 | API 服务与数据访问 |
| Agent | 自定义 Agent Loop | 单节点内的推理与工具调用 |
| 编排 | LangGraph + PostgresSaver | 状态流转、检查点、人工审核中断 |
| LLM | DeepSeek / OpenAI / Anthropic / Ollama（OpenAI 兼容与 Anthropic 协议） | 粗筛、摘要、抽取、趋势解读、报告、问答 |
| 数据库 | PostgreSQL 16 + pgvector | 元数据、实体、事件、指标、任务记录、向量 |
| 向量检索 | pgvector（`vector(1024)`，HNSW） | 文章分块、实体、知识条目语义检索 |
| Embedding | bge-m3（本地 ONNX，可切换 TEI / OpenAI 兼容） | 中英文混合检索，1024 维 |
| 抓取 | httpx / feedparser / trafilatura（Playwright 可选） | RSS 解析、正文提取、动态页面渲染 |
| 趋势 | Python 统计 + `heat_v1` 公式 | 时间序列指标、信号检测 |
| 对象存储 | S3 兼容（MinIO） | 原文快照（仅内部使用） |
| 异步任务 | Celery + Redis + Celery Beat | 定时抓取、分析、通知与维护任务 |
| 工具协议 | MCP（mcp 2.x） | 对外暴露只读检索/查询工具 |
| 前端 | Next.js 15 / React 19 / Ant Design 5 / ECharts / TanStack Query | 资讯、知识库、图谱、趋势、订阅与运维界面 |
| 可观测性 | Langfuse | Trace、Token、成本与评估 |

---

## 4. 系统架构

```text
用户指令 / 定时任务 / 订阅触发
        │
Research Orchestrator（意图识别 · 任务规划 · 依赖分析 · 调度）
        │  Runtime：LangGraph 管节点间状态流转 / 自定义 Agent Loop 管单节点推理与工具调用
        ├── Collector Agent   多源抓取、正文提取、去重
        ├── Analyst Agent     分类、摘要、实体与关系抽取、评分
        ├── Knowledge Agent   入库、事件聚类、主题归并、知识更新与冲突处理
        ├── Trend Agent       热度计算、新兴话题发现、趋势解读
        ├── Report Agent      日报、周报、专题报告（带引用）
        └── Review Layer      事实校验、引用核查、去重校验、人工抽检
        │
PostgreSQL + pgvector + S3 兼容对象存储（Articles/Entities/Events/Topics/Knowledge/Runs）
        └── Langfuse：Trace、Token、成本、评估
```

**数据处理流水线**：
`raw_documents`（L1~L3 去重）→ `articles`（粗筛、分类、摘要、评分、L4 去重）→ `article_chunks`（分块 + 向量化）→ `events`（事件聚类）→ `entities` / `topics`（抽取与归类）→ `knowledge_items`（沉淀 + citation）→ 每日指标与趋势信号 → `reports`（引用 + 审核 + 发布）。

**关键设计决策**：

1. **以事件而非文章计数**：转载先合并为事件，热度统计不失真。
2. **热度公式版本化**：`heat_v1` = 12·ln(1+事件数) + 15·Σ来源权重 + 4·ln(1+star 增速 7d/100) + 2·ln(1+讨论量/100)，版本随指标落库。
3. **知识时效管理**：知识条目四状态 + 强制引用；新证据到来时由 Knowledge Agent 判定冲突与更新。
4. **模型路由与成本**：粗筛/摘要用小模型，抽取与评分用中档，规划/趋势/报告/问答/核查用强模型；任务级 token 预算写入 `agent_runs`。
5. **可重跑**：`articles.model_version` / `prompt_version` 与评估集支持换模型或提示词后的批量重跑与对比。
6. **断点恢复**：`agent_runs.checkpoint` 保存 LangGraph 摘要状态，PostgresSaver 为恢复依据，Celery 任务保证幂等。

---

## 5. 项目目录

```text
.
├── CLAUDE.md                  # 上游依据（背景、功能、技术栈、约束、架构、数据模型）
├── DEVELOPMENT_PLAN.md        # 开发计划基线（架构/数据层/Agent 设计/接口/调度/评估）
├── schema.sql                 # 数据库结构（27 表 + 评审增补 S1~S10）
├── sources.md                 # 信源清单与分级（T1~T4）
├── .env.example               # 环境变量模板（复制为 .env）
├── .github/workflows/ci.yml   # CI：backend lint+pytest / frontend typecheck+build / compose config
├── docs/
│   ├── IMPLEMENTATION-PLAN.md # 里程碑与排期、风险、待审核清单、各期评审（§1.6~§1.8）
│   ├── PROGRESS.md            # 开发进度、实测记录与测试门禁
│   ├── TECHNICAL-DEBT.md      # 技术债与后续补全计划
│   ├── DEPLOYMENT.md          # 部署与运维手册
│   ├── COMPLETION-REPORT.md   # 项目完成度报告（交付汇总、验收证据、剩余项）
│   ├── review-decisions.md    # 评审决议 Q1~Q20
│   ├── langfuse-trace-points.md  # 轨迹埋点规范 T-01~T-24
│   ├── source-health-report.json         # 15 个一期信源健康检查（2026-12-14）
│   ├── source-health-report-policy.json  # 3 个政策信源健康检查（2026-12-17，3/3 ok）
│   └── REQUIREMENT_TRACEABILITY_MATRIX.md  # 需求追踪矩阵
├── backend/
│   ├── pyproject.toml         # 依赖与工具配置（extras: collector/agent/trend/storage/embedding/mcp/dev）
│   ├── alembic.ini / alembic/ # 迁移基线 versions/0001_baseline.py（执行 schema.sql）
│   ├── app/
│   │   ├── main.py            # FastAPI 入口（/healthz、/readyz、/api/v1/*）
│   │   ├── core/              # config / llm / embeddings / http / storage / observability / security / security_checks
│   │   ├── api/v1/            # runs/articles/sources/reports/reviews/search/auth/subscriptions/notifications/entities/topics/trends/knowledge/meta
│   │   ├── db/                # base.py（Vector(1024) 类型）、models.py（27 表）、session.py
│   │   ├── runtime/           # Agent Loop、工具白名单、预算与步数、上下文压缩、步骤审计
│   │   ├── agents/            # orchestrator/collector/analyst/knowledge/trend/report/reviewer + registry
│   │   ├── graph/             # plan → execute → human_review → finalize + checkpointer
│   │   ├── collectors/        # adapters（rss/html/github_api）、robots、ratelimit、service、external（GitHub/HN）
│   │   ├── mcp/               # server.py（5 个只读工具）
│   │   ├── pipeline/          # url、dedup（SimHash）、chunking、tokenizer（jieba）、evidence（逐字校验）
│   │   ├── prompts/           # analyst / knowledge / trend / report（含 report.interpret.v1）
│   │   ├── services/          # search（RRF/问答）、scoring、heat、trends、subscriptions、interpretation、recommendations、evaluation、perf、pricing、users、runs、alerts
│   │   └── workers/           # celery_app（队列/Beat）+ tasks/{orchestration,collect,analyze,knowledge,trend,report,subscriptions}
│   ├── scripts/               # init_db、seed_sources、seed_users、create_user、security_check、source_healthcheck、smoke_llm、smoke_analyst、eval_regression、eval_labels、calibrate_thresholds、perf_report、reindex_embeddings、run_mcp_server
│   └── tests/                 # unit/（304 用例）、integration/（17 个 DB 集成用例）、fixtures/sources/（18 源解析样本）
├── frontend/                  # Next.js 15 + React 19 + Ant Design 5 + ECharts + TanStack Query
│   └── src/
│       ├── app/               # 首页、资讯流/详情、检索问答、报告、信源、运行、审核、趋势、知识库、图谱、实体详情、订阅、通知
│       ├── components/        # AppShell（侧边导航）、Providers（TanStack Query）、PagePlaceholder
│       └── lib/               # api.ts（客户端与类型）、nav.ts（页面与分期清单）
└── deploy/
    ├── docker-compose.yml     # postgres(pgvector)/redis/minio/minio-init/api/worker/beat/frontend(profile)
    ├── docker-compose.prod.yml # 生产覆盖：PostgreSQL scram-sha-256 + 必填密码 + 带密码连接串
    ├── Dockerfile.backend     # api / worker / beat 共用镜像
    └── Dockerfile.frontend    # 前端镜像（node:20-alpine 多阶段构建）
```

根目录另含 `.env.example` 与 `.env.production.example`（生产模板，实际 `.env.production` 不入库）。

尚未创建：`backend/tests/fixtures/sources/`（每信源验收样本，见 TD-17）。

---

## 6. 环境要求

| 项 | 要求 | 说明 |
|---|---|---|
| Python | 3.12+（推荐 3.13） | 本地开发与脚本运行 |
| 包管理 | [uv](https://docs.astral.sh/uv/) | `uv venv` / `uv pip install` |
| Docker | Docker Desktop | PostgreSQL(pgvector)、Redis、MinIO、api/worker/beat |
| Node.js | 20+ | 前端开发与构建 |
| 磁盘 | ≥ 6 GB 可用 | bge-m3 ONNX 权重约 2.26 GB，镜像约 1.1 GB |
| 网络 | 可访问信源站点与 LLM API | 抓取遵守 robots 与限速；本机代理需注意本地模型绕行（TD-D08） |

**服务与端口**：

| 服务 | 地址 | 说明 |
|---|---|---|
| API | http://localhost:8000 | 文档 `/docs`，健康 `/healthz`、`/readyz` |
| PostgreSQL | 127.0.0.1:5432 | 用户/库 `airadar`，本地 trust（无密码） |
| MinIO | http://localhost:9001（API 9000） | 桶 `ai-radar-snapshots` 由 `minio-init` 创建 |
| 前端 | http://localhost:3000 | `npm run dev` 或 compose `frontend` profile |

---

## 7. 安装部署

> 完整生产部署、监控、备份与升级流程见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

### 7.1 配置环境变量

```bash
cp .env.example .env
# 编辑 .env：LLM_SMALL/MEDIUM/STRONG_*、EMBEDDING_*、JWT_SECRET 等；密钥不要提交
# 容器内数据库默认：DATABASE_URL=postgresql+psycopg://airadar@postgres:5432/airadar
```

### 7.2 启动基础设施并初始化数据库（首次）

数据存放在 Docker 命名卷（`ai-radar_pgdata`、`ai-radar_miniodata`），`down` 不丢数据，`down -v` 才会删除。

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres

# 二选一：A. 直接执行 schema.sql（当前主库即此方式；第 12 节含默认账号 admin / user001）
cd backend
.venv/Scripts/python.exe scripts/init_db.py --database-url "postgresql://airadar@localhost:5432/airadar"
cd ..
# B. Alembic（0001_baseline 执行 schema.sql，0002_seed_default_users 幂等写入默认账号）
# cd backend && DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m alembic -c alembic.ini upgrade head
```

已有数据库或需要重置账号时（幂等，已存在默认跳过；`--update-existing` 会重置密码/角色）：

```bash
cd backend
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe scripts/seed_users.py
# 上线前务必修改默认密码（Argon2id 哈希写入，脚本不落明文）：
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe scripts/create_user.py   --email admin --password '<强密码>' --role admin --update-existing
```

默认账号（仅开发/验收用，⚠ 上线前必须修改密码）：`admin` / `123456`（管理员，`admin@ai-radar.local`）、`user001` / `123456`（普通用户 viewer，`user001@ai-radar.local`）。登录时账户名可省略 `@ai-radar.local`。

### 7.3 启动后端服务

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d redis minio minio-init api worker-orchestration worker-collect beat
curl -s http://localhost:8000/readyz   # database ok / redis ok / LLM 已配置 / embedding bge-m3 1024
```

### 7.4 信源种子与健康检查

```bash
cd backend
# 15 个一期信源：预览 → 按健康检查报告写入并启用 ok/degraded
.venv/Scripts/python.exe scripts/seed_sources.py --dry-run
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe scripts/seed_sources.py --update-existing --enable-from-report ../docs/source-health-report.json

# 3 个政策信源（三期）：健康检查 3/3 ok 后启用
.venv/Scripts/python.exe scripts/source_healthcheck.py --include-policy \
  --only eu_ai_act,nist_ai,cac_gov_cn --output ../docs/source-health-report-policy.json
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe scripts/seed_sources.py --include-policy --update-existing \
  --enable-from-report ../docs/source-health-report-policy.json
```

### 7.5 本机开发（不使用容器跑 API）

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]" feedparser   # Linux/macOS 用 .venv/bin/python
# 本机运行时把 .env 主机名改为 localhost：DATABASE_URL / REDIS_URL / S3_ENDPOINT_URL
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

### 7.6 前端

```bash
cd frontend
npm install
npm run typecheck
npm run dev          # http://localhost:3000
npm run build
```

### 7.7 修改后端代码后重建镜像

```bash
docker compose --env-file .env -f deploy/docker-compose.yml build api
docker compose --env-file .env -f deploy/docker-compose.yml up -d api worker-orchestration worker-collect beat
```

### 7.8 生产部署（密码认证 + secrets）

```bash
# 1) 准备生产环境变量（权限 600，不入库）
cp .env.production.example .env.production && chmod 600 .env.production
#    至少填写：POSTGRES_PASSWORD（≥24 位随机）、DATABASE_URL（含同一密码）、JWT_SECRET（≥32 字符）、
#    CORS_ORIGINS（具体域名）、LLM_*、S3_SECRET_KEY、WEBHOOK_SIGNING_SECRET（如启用 Webhook）

# 2) 部署前自检（发现 error 会返回退出码 1）
cd backend
APP_ENV=production python scripts/security_check.py \
  --database-url "postgresql+psycopg://airadar:<密码>@localhost:5432/airadar"

# 3) 启动（生产覆盖文件启用 PostgreSQL scram-sha-256，连接串带密码）
docker compose --env-file .env.production \
  -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml up -d

# 4) 初始化账号：生产不写默认弱密码，随机密码只打印一次
python scripts/seed_users.py --random
#    或显式提供强密码：python scripts/seed_users.py --admin-password '<强密码>' --user-password '<强密码>'
```

> `APP_ENV=production` 时 API 启动会校验 JWT/CORS/数据库密码/Webhook/S3/初始密码，存在 error 直接拒绝启动。不要在生产执行 `schema.sql` 的旧默认账号初始化（已移除固定弱密码种子）。

---

## 8. 配置说明

全部配置通过环境变量注入（`backend/app/core/config.py`），模板见 `.env.example`。

| 配置组 | 关键变量 | 说明 |
|---|---|---|
| 模型路由 | `LLM_SMALL_*` / `LLM_MEDIUM_*` / `LLM_STRONG_*` | 供应商（openai/deepseek/anthropic/ollama）、模型名、Key、Base URL；三档可只配部分 |
| 成本单价 | `LLM_SMALL/MEDIUM/STRONG_INPUT_PRICE_PER_1K`、`..._OUTPUT_PRICE_PER_1K`、`PRICING_VERSION` | USD / 1K tokens；当前按 DeepSeek `deepseek-flash` 峰值+缓存未命中价配置（输入 0.0003、输出 0.0012，`pricing_v2`），`/api/v1/meta/pricing` 可查；0 表示未配置 |
| Embedding | `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` / `EMBEDDING_DIM=1024` / `EMBEDDING_MODEL_PATH` | 默认 `local_onnx` 加载 `D:/models/bge-m3`；也支持 `tei`、`openai_compatible`、`ollama` |
| 分析流水线 | `ANALYST_*` / `CHUNK_*` / `L4_DUPLICATE_THRESHOLD` | 批量上限 20、粗筛 1500 字/质量下限 30、分析正文上限 12000、分块 800/重叠 100、L4 阈值 0.95 |
| 版本化参数 | `SCORING_VERSION` / `HEAT_FORMULA_VERSION` / `DETECTOR_VERSION` | 评分权重与阈值、热度系数、信号检测规则版本，随结果落库 |
| 数据库/队列 | `POSTGRES_*` / `DATABASE_URL` / `REDIS_URL` | 本地开发默认 trust；生产用 `docker-compose.prod.yml` 启用 `scram-sha-256` 并要求 `POSTGRES_PASSWORD`，连接串带密码 |
| 对象存储 | `S3_*` | 原文快照仅内部使用，默认不存全文，保留 180 天 |
| 订阅与通知 | `SUBSCRIPTION_SCAN_DAYS` / `NOTIFICATION_MAX_ATTEMPTS` / `NOTIFICATION_RETRY_BACKOFF_SECONDS` / `DEFAULT_USER_EMAIL` | 匹配回溯天数（2）、重试上限（3）、退避（5s）、后台任务/测试默认用户（登录用户的订阅归属当前用户，非 admin 仅见本人） |
| Webhook | `WEBHOOK_URL` / `WEBHOOK_SIGNING_SECRET` | 通知 Webhook 与 HMAC 密钥（`X-AI-Radar-Signature: sha256=<hmac>`）；未配置仅站内 |
| 邮件 | `SMTP_HOST/PORT/USER/PASSWORD/FROM/USE_TLS` | 未配置时邮件通道记 failed，不阻断站内 |
| 告警 | `ALERT_WEBHOOK_URL` | 信源停用、任务失败、预算超限 |
| 观测 | `LANGFUSE_HOST` / `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | Trace/Token/成本；`app/core/observability.py` |
| 抓取凭据 | `USER_AGENT` / `GITHUB_TOKEN` | GitHub Releases 走 REST API（匿名 60 次/小时，认证 5000 次/小时） |
| 认证 | `JWT_SECRET` / `JWT_ACCESS_TTL_MINUTES`（30）/ `JWT_REFRESH_TTL_DAYS`（7）/ `AUTH_EMAIL_DOMAIN` / `BOOTSTRAP_ADMIN_PASSWORD` / `BOOTSTRAP_USER_PASSWORD` / `PASSWORD_MIN_LENGTH` | 邮箱密码 + JWT（Argon2id、Bearer access/refresh、RBAC admin/editor/viewer），不开放注册；生产拒绝弱密码，账号用 `scripts/seed_users.py --random` 初始化（§7.8） |
| 前端 | `NEXT_PUBLIC_API_BASE_URL` | 默认 `http://localhost:8000`，构建期注入 |

**当前本机配置（2026-12-16 实测）**：

| 项 | 配置 | 实测 |
|---|---|---|
| LLM 三档 | DeepSeek `deepseek-flash`（`https://api.deepseek.com`） | 三档均回复 `pong` |
| Embedding | 本地 ModelScope ONNX `D:/models/bge-m3`（hidden 1024、CLS pooling、max_len 8192） | `dim=1024`；冷启动约 3.9s；容器内经只读挂载 `/models/bge-m3`（冷启动约 18s） |

> 更换 Embedding 模型或路径后必须重建向量：`backend/scripts/reindex_embeddings.py`（默认只补缺失/`embedding_model` 不一致的 chunk，`--all` 全量，支持 `--limit`/`--batch-size`/`--dry-run`）。维度变化需同步修改所有 `vector(1024)` 字段并重建 HNSW 索引。

**数据库与数据持久化（本地）**：

| 项 | 取值 |
|---|---|
| 容器/镜像 | `ai-radar-postgres-1`（`pgvector/pgvector:pg16`，仅绑定 `127.0.0.1:5432`） |
| 认证 | `POSTGRES_HOST_AUTH_METHOD=trust`（免密）；`POSTGRES_USER=airadar`、`POSTGRES_DB=airadar` |
| 连接串 | 容器内 `postgresql+psycopg://airadar@postgres:5432/airadar`；本机 `postgresql+psycopg://airadar@localhost:5432/airadar` |
| 数据卷 | `ai-radar_pgdata`、`ai-radar_miniodata`；清空用 `down -v`（谨慎） |
| 表结构 | 27 张业务表 + `alembic_version` + 4 张 LangGraph 检查点表 |

> trust 认证仅适用于本地开发；对外部署前必须改密码认证（TD-D12）。

---

## 9. 使用示例

API 文档：<http://localhost:8000/docs>。以下示例默认后端在 `localhost:8000`。

### 9.0 登录与权限（Bearer JWT）

不开放自助注册，账号由管理员通过 `scripts/create_user.py` / `scripts/seed_users.py` 创建。初始化账号：`admin` / `123456`（管理员）、`user001` / `123456`（普通用户 viewer），⚠ 上线前必改密码。

```bash
# 登录（email 可填完整邮箱或账户名 admin / user001）
curl -s -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json"   -d '{"email":"admin","password":"123456"}'
# → {"access_token":"...","refresh_token":"...","token_type":"bearer","expires_in":1800,"refresh_expires_in":604800,"user":{...}}

TOKEN=<access_token>
curl -s http://localhost:8000/api/v1/me -H "Authorization: Bearer $TOKEN"        # 当前用户与角色
curl -s -X POST http://localhost:8000/api/v1/auth/refresh -H "Content-Type: application/json"   -d '{"refresh_token":"<refresh_token>"}'                                       # 轮换 access/refresh
```

权限矩阵（DEVELOPMENT_PLAN §9）：`viewer` 可查看/检索问答并管理本人订阅与通知；`editor` 额外可创建任务、生成报告与单条解读、触发采集、提交人工审核与发布、触发订阅匹配；`admin` 额外可管理信源。未认证 401，角色不足 403。**以下写接口、审核、发布、订阅/通知与问答示例需带 `-H "Authorization: Bearer $TOKEN"`**（示例中省略）；公开读接口无需登录。

### 9.1 创建任务（采集 / 分析 / 报告 / 复合）

```bash
# 采集：目标中可写信源 seed_key 与「最多 N 条」
curl -s -X POST http://localhost:8000/api/v1/runs \
  -H "Content-Type: application/json" \
  -d '{"goal":"抓取 simonwillison 最新资讯，最多 2 条"}'
# → 201 {"id":1,"status":"queued","enqueued":true,...}

# 分析待处理资讯
curl -s -X POST http://localhost:8000/api/v1/runs -H "Content-Type: application/json" \
  -d '{"goal":"分析待处理资讯，最多 3 条"}'

# 复合任务：采集 → 分析 → 知识 → 趋势 → 周报（需人工审核）
curl -s -X POST http://localhost:8000/api/v1/runs -H "Content-Type: application/json" \
  -d '{"goal":"抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报"}'
```

```bash
curl -s http://localhost:8000/api/v1/runs/1            # 状态/计划/token/checkpoint
curl -s http://localhost:8000/api/v1/runs/1/steps      # 每步 agent/tool/IO/耗时
curl -N http://localhost:8000/api/v1/runs/1/stream     # SSE：step / status
curl -s -X POST http://localhost:8000/api/v1/runs/1/resume -H "Content-Type: application/json" \
  -d '{"decision":"approve"}'                          # waiting_review / failed 时恢复
curl -s -X POST http://localhost:8000/api/v1/runs/1/cancel
```

### 9.2 检索与带引用问答

```bash
curl -s -X POST http://localhost:8000/api/v1/search -H "Content-Type: application/json" \
  -d '{"query":"多模态智能体的长期记忆评测","top_k":5}'

curl -s -X POST http://localhost:8000/api/v1/qa -H "Content-Type: application/json" \
  -d '{"question":"最近有哪些 Agent 记忆评测基准？","top_k":5}'
# 追加 "stream": true 走 SSE（当前为整段 delta，非 token 级）
```

返回结构：

```text
# POST /api/v1/search
{"query":"...","results":[{"article_id":28,"chunk_id":41,"title":"...","url":"https://...","final_score":69.35,"source_name":"arXiv cs.AI","snippet":"...","rrf_score":0.032258}],"keyword_candidates":12,"vector_candidates":30,"vector_ok":true}

# POST /api/v1/qa
{"answer":"……[1][2]","citations":[{"n":1,"article_id":28,"title":"...","url":"https://..."}],"retrieved":5,"vector_ok":true,"tokens_in":1203,"tokens_out":210,"model":"deepseek-flash"}
```

`vector_ok=false` 表示 Embedding 不可用，已自动降级为关键词检索。

### 9.3 报告

```bash
# 生成日报（异步 run）
curl -s -X POST http://localhost:8000/api/v1/reports -H "Content-Type: application/json" \
  -d '{"report_type":"daily","focus":"Agent 方向"}'
# 生成周报
curl -s -X POST http://localhost:8000/api/v1/reports -H "Content-Type: application/json" \
  -d '{"report_type":"weekly"}'

curl -s http://localhost:8000/api/v1/reports            # 列表
curl -s http://localhost:8000/api/v1/reports/8          # 详情（含编号引用）
curl -s -X POST http://localhost:8000/api/v1/reports/8/publish   # reviewing → published
```

**单条解读与重点推荐**（FR-RPT-01）：

```bash
# 重点推荐：默认 final_score ≥ 75 且最近 7 天，附可解释理由
curl -s "http://localhost:8000/api/v1/articles/recommended?limit=5&min_score=75&days=7"

# 生成单条解读（同步执行强模型 → 写 reports(custom) + 引用 → Reviewer 引用校验）
curl -s -X POST http://localhost:8000/api/v1/articles/28/interpret

# 读取最近一次解读（未生成返回 404）
curl -s http://localhost:8000/api/v1/articles/28/interpretation
```

解读返回含 `report_id/status/interpretation/content_md/citations/generation_method`；`interpretation` 分「发生了什么 / 为什么值得关注 / 解读要点（附原文证据）/ 谁应该关注 / 可靠性提示」。T3/T4 或待证实文章不会出现「重点关注」，模型不可用或证据校验两次失败时降级模板（`generation_method=template`）。

### 9.4 订阅与通知

```bash
# 四种 target_type：topic/entity/source 需给对应 id；keyword 用 keyword_query
curl -s -X POST http://localhost:8000/api/v1/subscriptions -H "Content-Type: application/json" \
  -d '{"target_type":"keyword","keyword_query":"agent memory","min_score":60,"channel":"in_app","frequency":"realtime","active":true}'

curl -s http://localhost:8000/api/v1/subscriptions
curl -s -X PATCH http://localhost:8000/api/v1/subscriptions/1 -H "Content-Type: application/json" -d '{"active":false}'
curl -s -X DELETE http://localhost:8000/api/v1/subscriptions/1
curl -s -X POST http://localhost:8000/api/v1/subscriptions/run   # 立即匹配 + 投递

curl -s "http://localhost:8000/api/v1/notifications?unread_only=true"
curl -s -X POST http://localhost:8000/api/v1/notifications/read -H "Content-Type: application/json" -d '{"ids":[1,2]}'
```

匹配规则：目标命中且 `final_score ≥ min_score`（缺省 60）；频率闸门 `realtime` 每轮参与、`daily` 24h 内跳过、`weekly` 7 天内跳过；同一订阅同一文章只推一次。

### 9.5 图谱、实体与趋势

```bash
curl -s "http://localhost:8000/api/v1/graph?entity_id=5&depth=1&limit=30"   # 实体子图
curl -s "http://localhost:8000/api/v1/graph?topic_id=5&depth=2&limit=30"    # 主题子图
curl -s http://localhost:8000/api/v1/entities/5                            # 实体详情（关系/文章）
curl -s "http://localhost:8000/api/v1/entities?q=agent&limit=20"
curl -s "http://localhost:8000/api/v1/trends/overview?days=7"
curl -s "http://localhost:8000/api/v1/trends/signals?trend_type=emerging&limit=10"
curl -s "http://localhost:8000/api/v1/knowledge?status=active&limit=20"
```

### 9.6 MCP Server（供外部 Agent 调用）

```bash
cd backend
uv pip install --python .venv/Scripts/python.exe ".[mcp]"
.venv/Scripts/python.exe scripts/run_mcp_server.py --selftest        # 直调 5 个只读工具
.venv/Scripts/python.exe scripts/run_mcp_server.py                   # stdio（客户端拉起）
.venv/Scripts/python.exe scripts/run_mcp_server.py --transport streamable-http
```

客户端配置示例（Claude Desktop）：

```json
{
  "mcpServers": {
    "ai-radar": {
      "command": "D:/path/to/backend/.venv/Scripts/python.exe",
      "args": ["scripts/run_mcp_server.py"],
      "cwd": "D:/path/to/backend",
      "env": {"DATABASE_URL": "postgresql+psycopg://airadar@localhost:5432/airadar"}
    }
  }
}
```

工具均为只读：`search_articles`、`get_article`、`search_knowledge`、`get_trend_overview`、`list_sources`。

### 9.7 元信息与安全自检

```bash
# 评分/热度/单价版本与系数（核对成本口径）
curl -s http://localhost:8000/api/v1/meta/scoring
curl -s http://localhost:8000/api/v1/meta/heat
curl -s http://localhost:8000/api/v1/meta/pricing

# 上线前安全自检（可加 --database-url 检查默认账号是否仍为弱密码；有 error 返回 1）
cd backend
python scripts/security_check.py --database-url "postgresql+psycopg://airadar@localhost:5432/airadar"
```

---

## 10. 核心流程

### 10.1 任务执行（Orchestrator + LangGraph + Agent Loop）

1. **Orchestrator** 识别意图（collect / analyze / knowledge / trend / report / qa / track / composite），优先走确定性 DAG 模板，并从目标文本提取信源与「最多 N 条」；未命中模板时用强模型 Agent Loop + 只读工具生成计划（Pydantic 校验 + 防环）。
2. **LangGraph** 负责节点间状态：`plan → execute（就绪节点可并行）→ human_review（interrupt）→ finalize`；PostgresSaver 持久化检查点，`agent_runs.checkpoint` 保存摘要；`waiting_review` 可 approve/reject 恢复。
3. **Agent Loop（Runtime）** 只负责单节点内的推理与工具调用：JSON 输出校验与一次纠正、token 预算与最大步数硬限制、只读工具自动重试/写工具不重试、上下文压缩（≥70% 预算折叠旧工具结果）、逐步骤写 `agent_steps`。

### 10.2 内容生产流水线

`raw_documents`（URL/内容哈希/SimHash 去重）→ `articles`（粗筛 → 分类/摘要/要点证据校验/评分 → L4 向量去重）→ `article_chunks`（分块 + Embedding + jieba `tsv`）→ `events`（事件归并，T1 优先 canonical）→ `entities` / `topics` → `knowledge_items`（四状态 + 强制引用）→ 每日指标与趋势信号 → `reports`（引用、Reviewer 校验、人工发布）。

### 10.3 订阅匹配与通知

`match_subscriptions`（Beat 每 10 分钟）→ 扫近期文章 → 目标匹配 + 分数过滤 + 频率闸门 → 写 `notifications`（`(subscription_id, article_id)` 去重）→ `deliver_notifications`（Beat 每 2 分钟）→ 站内直发 / SMTP 邮件 / Webhook（HMAC 签名，失败按上限重试）。

### 10.4 定时调度（Celery Beat，12 项）

| 任务 | 频率 | 说明 |
|---|---|---|
| `dispatch-due-sources` | 每 5 分钟 | 对到期信源投递 `collect_source`（Redis 锁防并发） |
| `ingest-knowledge` | 每 30 分钟 | 文章 → 事件/主题/知识条目 |
| `match-subscriptions` | 每 10 分钟 | 订阅匹配并生成通知 |
| `deliver-notifications` | 每 2 分钟 | 通知投递与重试 |
| `compute-daily-metrics` | 每日 00:30 | 主题/实体热度指标（`heat_v1`） |
| `detect-daily-trends` | 每日 01:00 | emerging / surging / declining / co_occurrence |
| `capture-external-signals` | 每日 01:30 | GitHub stars/forks、HN 点数/评论 |
| `knowledge-reconcile` | 每日 03:00 | 知识过期与冲突复核 |
| `discover-topics` | 每日 02:30 | 候选话题发现（BERTopic 优先，缺依赖回退 TF-IDF） |
| `daily-brief` | 每日 07:30 | 日报生成 |
| `weekly-trends` | 周一 07:00 | 周趋势汇总 |
| `weekly-report` | 周一 07:30 | 周报生成 |

---

## 11. 开发规范

1. **以计划为依据**：设计开发前阅读 [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) 对应章节；排期与风险看 [docs/IMPLEMENTATION-PLAN.md](docs/IMPLEMENTATION-PLAN.md)；文档未定义事项先登记到 [docs/review-decisions.md](docs/review-decisions.md) 提交人工确认，不自行编造。
2. **分层与职责**：API（`app/api/v1`）只做参数校验与序列化；业务逻辑放 `app/services`；Agent 只做单节点推理与工具调用；状态流转只在 LangGraph；数据访问统一走 `app/db/models.py`。
3. **代码风格**：`ruff`（line-length 140、target py312、规则 E/F/I/UP/B）；新增依赖写入 `pyproject.toml` 对应 extra，不散落安装。
4. **测试要求**：新增功能需配单元测试；涉及数据库/事务的放 `tests/integration`（`@pytest.mark.db`）。提交前执行：

   ```bash
   cd backend
   .venv/Scripts/python.exe -m pytest -q
   .venv/Scripts/python.exe -m ruff check app scripts tests
   RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
     .venv/Scripts/python.exe -m pytest -q tests/integration
   # 上线前：安全配置检查（生产强制）+ 评估批次门禁（回退退出码 2）
   .venv/Scripts/python.exe scripts/security_check.py
   .venv/Scripts/python.exe scripts/eval_regression.py --compare --fail-on-regression
   # 标注与阈值校准（按需）：导出工作表 → 人工复核 → 导入/提升金标
   .venv/Scripts/python.exe scripts/eval_labels.py --export eval-worksheet.jsonl --with-predictions
   .venv/Scripts/python.exe scripts/eval_labels.py --summary
   .venv/Scripts/python.exe scripts/calibrate_thresholds.py --dry-run
   ```

5. **评估与性能回归**：更换模型或提示词必须跑 `scripts/eval_regression.py`（六类任务，`--judge` 真实 LLM 判定、`--compare` 批次对比、`--label-source auto|human|baseline`），结果写 `eval_cases`/`eval_results`；标注来源 `label_source` 区分 `human`（人工金标）与 `baseline`（产出基线，不得对外宣称准确率），用 `scripts/eval_labels.py` 导出/导入/`--promote`；端到端延迟用 `scripts/perf_report.py`（P50/P95/P99、按日聚合、样本不足会标记 `insufficient_samples`）；去重/事件归并阈值用 `scripts/calibrate_thresholds.py` 扫描后人工确认再调整。
6. **轨迹埋点**：以已审核的 [docs/langfuse-trace-points.md](docs/langfuse-trace-points.md)（T-01~T-24）为准；新增/调整埋点须先更新清单并重新提交人工审核。
7. **文档增量维护**：每完成一项任务，更新 `docs/PROGRESS.md`、需求矩阵状态与「增量更新记录」，关闭/登记技术债到 `docs/TECHNICAL-DEBT.md`。
8. **提交约定**：不提交 `.env`、密钥或快照数据（`.gitignore` 已排除）；后端改动后按 §7.7 重建镜像。

---

## 12. 后续规划

### 12.1 已完成 / 进行中 / 待开发

| 状态 | 内容 |
|---|---|
| ✅ 已完成 | 阶段 0 工程地基；一期采集/分析/检索问答/日报/Reviewer/业务 API/前端/认证与 RBAC；二期知识沉淀/趋势/周报深化/评估扩展/单条解读与重点推荐/候选话题发现与实体向量合并；三期订阅通知/图谱/政策信源（含解析校准）/MCP/部署手册；模型单价表与 `cost_usd`、默认账号弱密码治理、评估回归 CI 门禁与托管实跑、生产 PostgreSQL 密码认证与 secrets 校验、「我的通知/订阅」按用户隔离、每信源验收样本与 Playwright 降级、L4 多 chunk 判重、阈值校准脚本 |
| 🟡 进行中 | 人工金标与规模扩充（TD-10 余项，工具已就绪待人工复核）；订阅命中触发定向知识复核（TD-D24）；更多信源按批接入（TD-14 余项）；性能统计缺持续调度样本与压测（NFR-PERF-01 余项） |
| ⬜ 待开发（上线前 P1） | 快照清理任务（TD-D11）；真实模型冒烟需在仓库配置 `LLM_*` Secrets 后手动触发；真实转载/同事件样本的阈值校准结论需人工确认后调整默认值 |
| ⬜ 待开发（二期余项/P2） | 外部信号扩展到 HF/Reddit（TD-D22）；知识冲突召回增强（TD-D23）；专题报告与 LLM 编辑视角（TD-04） |

### 12.2 已知限制

- **订阅**：命中不触发定向 `knowledge.reconcile`；通知表无 payload 字段（读取时拼装）；订阅/通知已按登录用户隔离（admin 可管理全部），仍无用户级静音时段，Webhook 地址与密钥为全局配置。
- **信源**：HTML 采集已按站点选择器解析（GitHub Trending/机器之心/HF Papers/Anthropic/政策源等），机器之心等 JS 壳页优先 Playwright、缺浏览器自动降级 HTTP；作者/发布时间用 meta/JSON-LD 兜底，缺失不阻塞；站点改版由健康检查 `structure_changed` 告警，选择器需随改版维护。
- **去重与事件**：L4 已由首 chunk 升级为多 chunk 最大相似度/质心判重（阈值默认 0.95，可用 `scripts/calibrate_thresholds.py` 校准）；事件归并默认余弦 0.85/标题 0.3，同样支持样本校准后人工调整。
- **知识冲突**：仅在「同实体 + 同主题 + 同标题」命中时判定，表述差异大的冲突可能漏判；实体归一已支持向量候选 + LLM 确认（无 LLM 时仅接受 ≥0.97 高置信自动合并）。
- **成本与观测**：`cost_usd` 已按 `LLM_*_PRICE_PER_1K` 单价表计算；当前单价取自 DeepSeek `deepseek-flash` 官网（`pricing_v2`，峰值+缓存未命中），因此是**上限估算**（未区分缓存命中与峰谷）；单篇 token 预算非硬中断；性能统计已可计算 P50/P95/P99，但当前样本（9 篇）不足 100 条门槛，仅作参考。
- **问答流式**：`/qa?stream=true` 为整段 delta，非 token 级流式。
- **运维/安全**：前端 Docker 镜像未实测构建；CI 已托管实跑通过（真实模型冒烟需配置 Secrets）；本地 PostgreSQL 仍为 trust（生产用 `docker-compose.prod.yml` 切 scram-sha-256）；开发库默认账号 `admin` / `user001` 密码为 `123456`（生产不会生成弱密码，可用 `scripts/seed_users.py --random` 初始化）；读接口当前公开，写接口/审核/发布/订阅通知接口需 Bearer JWT。
- **Embedding**：更换模型/路径后必须执行 `scripts/reindex_embeddings.py`，否则新旧向量空间不一致会导致召回下降。

完整清单与优先级见 [docs/TECHNICAL-DEBT.md](docs/TECHNICAL-DEBT.md)。

### 12.3 文档导航

| 文档 | 说明 |
|---|---|
| [CLAUDE.md](CLAUDE.md) | 项目上游依据：背景、核心功能、技术栈、约束、架构、数据模型、信源策略、设计决策 |
| [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) | 开发计划基线：模块、数据层、Agent 设计、评分与热度公式、API、调度、认证、前端、评估、测试、部署 |
| [docs/PROGRESS.md](docs/PROGRESS.md) | 开发进度：阶段状态、里程碑、实测记录、测试门禁与下一步 |
| [docs/IMPLEMENTATION-PLAN.md](docs/IMPLEMENTATION-PLAN.md) | 里程碑与排期、风险与应对、待人工审核清单（Q1~Q20）、各期期终评审 |
| [docs/REQUIREMENT_TRACEABILITY_MATRIX.md](docs/REQUIREMENT_TRACEABILITY_MATRIX.md) | 需求追踪矩阵：需求 ID → 设计条款 → 代码/测试产物 → 状态 |
| [docs/TECHNICAL-DEBT.md](docs/TECHNICAL-DEBT.md) | 技术债：未实现功能、已知缺陷、风险跟踪与补全计划 |
| [docs/COMPLETION-REPORT.md](docs/COMPLETION-REPORT.md) | 项目完成度报告（交付汇总、验收证据与剩余项） |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | 部署与运维手册：环境、配置、首次部署、调度、监控、备份、故障排查、升级、MCP 接入 |
| [docs/review-decisions.md](docs/review-decisions.md) | 人工评审决议 Q1~Q20 |
| [docs/langfuse-trace-points.md](docs/langfuse-trace-points.md) | Langfuse 轨迹埋点规范 T-01~T-24 |
| [schema.sql](schema.sql) | 建表脚本（27 表，含 S1~S10 增补） |
| [sources.md](sources.md) | 信源清单与分级、抓取合规约定 |

### 12.4 免责与合规

- 抓取遵守 robots.txt、按域名限速、使用明确 User-Agent；连续失败的信源自动停用并告警。
- 默认只存储摘要与元数据（`sources.store_full_text=false`），原文快照仅内部使用，对外展示附原文链接。
- 不接入 X（Twitter）、微信公众号与付费墙正文。
