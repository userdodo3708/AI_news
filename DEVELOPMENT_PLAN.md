# AI Radar 开发计划文档

> 版本：v0.5（2026-12-15 文档拆分：原第 15~17 章「里程碑与排期 / 风险与应对 / 待人工审核确认事项清单」独立为 `docs/IMPLEMENTATION-PLAN.md`；新增 `docs/PROGRESS.md`（开发进度）与 `docs/TECHNICAL-DEBT.md`（遗留问题与后续计划），本文只保留设计与实施基线）
> 历史：v0.4（2026-12-14 Q19 审核通过：T-01~T-24 轨迹埋点及命名约定、评估对接映射全部采纳，已并入 §6.9 成为正式规范）；v0.3（2026-12-14 同步 `CLAUDE.md` 新增约束「项目关键节点进行轨迹埋点，先列出符合 Langfuse 评估的轨迹位置信息进行人工审核，符合条件后并入项目规范」：新增 §6.9 与候选清单 `docs/langfuse-trace-points.md`；新增 `README.md` 与 `docs/REQUIREMENT_TRACEABILITY_MATRIX.md` 需求追踪矩阵）；v0.2（2026-12-14 评审通过：Q1~Q18 按建议默认值执行，S1~S10 已合入 `schema.sql`，决议记录见 `docs/review-decisions.md`）；v0.1（初稿）
> 日期：2026-12-15
> 依据：`CLAUDE.md`、`schema.sql`、`sources.md`
> 状态：本文档为项目执行的基线计划。标注 **【既定】** 的内容直接来自上述三份文档；标注 **【建议】** 的是本计划为补全 `CLAUDE.md`「待补充」章节给出的初稿或默认值；标注 **【待确认】** 的事项已统一迁入 `docs/IMPLEMENTATION-PLAN.md` 第 3 章（Q1~Q18 已确认按建议默认值执行，Q19 全部采纳，Q20 改用 GitHub API，详见 `docs/review-decisions.md`）。
> 需求完成度与实现映射见 `docs/REQUIREMENT_TRACEABILITY_MATRIX.md`；里程碑/风险/审核清单见 `docs/IMPLEMENTATION-PLAN.md`；开发进度见 `docs/PROGRESS.md`；遗留问题与补全计划见 `docs/TECHNICAL-DEBT.md`。

---

## 目录

1. [项目概述与范围](#1-项目概述与范围)
2. [总体架构与模块划分](#2-总体架构与模块划分)
3. [目录结构](#3-目录结构)
4. [技术栈落地](#4-技术栈落地)
5. [数据层与 schema 增补建议](#5-数据层与-schema-增补建议)
6. [核心模块详细设计](#6-核心模块详细设计)
7. [FastAPI 接口清单](#7-fastapi-接口清单)
8. [Celery 任务拆分、幂等与调度](#8-celery-任务拆分幂等与调度)
9. [认证、多用户与权限](#9-认证多用户与权限)
10. [前端页面规划](#10-前端页面规划)
11. [信源接入与采集稳定性](#11-信源接入与采集稳定性)
12. [评估与质量体系](#12-评估与质量体系)
13. [测试策略](#13-测试策略)
14. [部署方案与环境配置](#14-部署方案与环境配置)
15. [里程碑、风险与审核清单（独立文档）](docs/IMPLEMENTATION-PLAN.md)

---

## 1. 项目概述与范围

### 1.1 目标【既定】

AI Radar 是 AI 领域资讯情报智能体：自动采集论文、模型发布、开源项目、融资、政策、技术博客等资讯，经去重、分类、摘要、实体抽取后沉淀为可检索知识库，并持续产出趋势分析、日报与周报。

最终验收场景：用户告诉 Agent「帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报」，Agent 自动完成全流程。

### 1.2 范围边界【既定】

| 范围内 | 范围外（近期不做） |
|---|---|
| 一期 5~15 个稳定信源采集与去重 | X（Twitter）、微信公众号、付费墙正文 |
| 摘要、分类、实体与关系抽取、评分 | 多租户计费、开放注册 |
| 结构化入库与混合检索问答 | 移动端原生 App |
| 每日简报 | 实时流式采集（分钟级以下） |
| 二期：事件聚类、趋势看板、周报、评估集 | 模型训练/微调 |
| 三期：订阅推送、知识图谱页、政策信源、MCP 扩展 | 对外数据 API 商业化 |

### 1.3 默认仅存摘要与元数据【既定】

`sources.store_full_text=false` 为默认值。正文快照仅存对象存储供内部处理与核查使用，对外展示只给摘要、要点与原文链接。

---

## 2. 总体架构与模块划分

### 2.1 架构【既定】

**Research Orchestrator + 多个专业 Worker + 共享知识数据层**，外围由 Runtime 管理执行、状态、工具权限和恢复机制。

```mermaid
flowchart TD
    T["用户指令 / 定时任务 / 订阅触发"] --> O["Research Orchestrator<br/>意图识别 · 任务规划 · 依赖分析 · 调度"]
    O --> R["Runtime<br/>LangGraph 状态流转 · 预算 · 重试 · 检查点 · 工具权限"]
    R --> C["Collector Agent<br/>多源抓取 · 正文提取 · 去重"]
    R --> A["Analyst Agent<br/>分类 · 摘要 · 实体关系抽取 · 评分"]
    R --> K["Knowledge Agent<br/>入库 · 事件聚类 · 主题归并 · 知识更新与冲突"]
    R --> TR["Trend Agent<br/>热度计算 · 新兴话题 · 趋势解读"]
    R --> RP["Report Agent<br/>日报 · 周报 · 专题"]
    C --> RL["Review Layer<br/>事实校验 · 引用核查 · 去重校验 · 人工抽检"]
    A --> RL
    K --> RL
    TR --> RL
    RP --> RL
    RL --> DB[("PostgreSQL + pgvector<br/>Articles · Entities · Events · Topics · Knowledge · Runs")]
    C --> S3[("S3 兼容对象存储<br/>原文快照（内部）")]
    R -. Trace .-> LF["Langfuse"]
```

### 2.2 职责边界（不重复管理同一份状态）【既定 + 落地约定】

| 层 | 负责 | 不负责 |
|---|---|---|
| LangGraph（Runtime） | 节点间状态流转、分支与并行、人工抽检中断（interrupt）、检查点保存与恢复 | 节点内部的推理细节 |
| Agent Loop | 单节点内的「推理 → 工具调用 → 观察」循环、决定何时调用哪个工具 | 跨节点跳转、其他节点的状态 |
| 工具层 | 对知识数据层的读写封装，带权限校验与审计（写入 `agent_steps`） | 业务判断 |
| 数据层 | 唯一事实来源（PostgreSQL + pgvector + 对象存储） | 流程控制 |

**落地约定【建议】**：
- LangGraph 的 checkpointer 使用 PostgreSQL（持久化），以 `thread_id = agent_run_id` 关联；同时在关键节点结束时把精简状态写回 `agent_runs.checkpoint` 作为可读快照，二者只以 LangGraph checkpointer 为恢复依据，避免双写冲突。
- 每个节点 = 一次 Agent Loop 调用；节点内部循环状态（消息历史压缩后的上下文）不跨节点持久化为业务状态。

### 2.3 端到端数据流【既定】

`raw_documents`（去重）→ `articles`（摘要、分类、评分）→ `article_chunks`（向量化）→ `events`（聚类）→ `entities` / `topics`（抽取与归类）→ `knowledge_items`（沉淀）→ 每日指标与趋势信号 → `reports`。

对应到「节点间」的 LangGraph 流程【建议】：

```mermaid
flowchart LR
    P["plan<br/>意图识别 + 任务 DAG"] --> DS["dispatch<br/>按 DAG 并行 Send"]
    DS --> CO["collect<br/>Collector"]
    DS --> AN["analyze<br/>Analyst"]
    DS --> KN["knowledge<br/>Knowledge"]
    DS --> TD["trend<br/>Trend"]
    DS --> RP["report<br/>Report"]
    AN --> RV["review<br/>Review Layer"]
    KN --> RV
    TD --> RV
    RP --> RV
    RV -->|全部通过| AG["aggregate → finalize"]
    RV -->|需人工抽检| HR["human_review（interrupt）"]
    HR --> AG
    RV -->|失败且可重试| DS
```

说明：不同意图的 DAG 不同，例如「抓取过去 7 天 AI Agent 资讯并生成周报」会串起 `collect → analyze → knowledge → trend → report → review`，其中 `analyze` 内部按文章粒度扇出并行；而「查询某主题本周热度」只走 `trend → report`（读已入库数据）。

---

## 3. 目录结构

【建议】采用单仓库（monorepo），后端 Python 包 + 前端 Next.js + 运维脚本：

```text
ai-radar/
├── CLAUDE.md
├── schema.sql
├── sources.md
├── DEVELOPMENT_PLAN.md
├── docs/                          # 评审记录、接口文档摘录、架构决策（ADR）
├── backend/
│   ├── pyproject.toml
│   ├── alembic/                   # 迁移脚本（基线 = 审核后的 schema.sql）
│   ├── app/
│   │   ├── main.py                # FastAPI 入口
│   │   ├── core/
│   │   │   ├── config.py          # pydantic-settings，读取环境变量
│   │   │   ├── security.py        # JWT、密码哈希、RBAC 依赖
│   │   │   ├── llm.py             # 模型路由（按任务 → 模型档位）、token 计数
│   │   │   ├── embeddings.py      # Embedding 客户端（本地 ONNX bge-m3 / OpenAI 兼容 / TEI，1024 维）
│   │   │   ├── storage.py         # S3/MinIO 客户端
│   │   │   ├── observability.py   # Langfuse trace 封装
│   │   │   └── logging.py
│   │   ├── api/v1/                # 路由层：runs, articles, search, qa, entities, topics,
│   │   │                          # trends, knowledge, reports, subscriptions, sources,
│   │   │                          # reviews, evals, auth
│   │   ├── db/
│   │   │   ├── session.py
│   │   │   └── models/            # SQLAlchemy 模型（与 schema.sql 一一对应）
│   │   ├── schemas/               # Pydantic 请求/响应模型
│   │   ├── graph/                 # LangGraph：state.py, builder.py, nodes/*.py, checkpointer.py
│   │   ├── runtime/               # Agent Loop、预算、重试、上下文压缩、工具注册与权限
│   │   ├── agents/                # orchestrator, collector, analyst, knowledge, trend,
│   │   │                          # report, reviewer
│   │   ├── tools/                 # 供各 Agent 调用的工具函数（读写数据层）
│   │   ├── collectors/            # 各信源适配器（rss/api/html/playwright/github_api）
│   │   ├── pipeline/              # 去重、正文提取、分块、向量化、评分、事件聚类
│   │   ├── services/              # retrieval, qa, heat, trend_detect, notifications, reports
│   │   ├── prompts/               # 版本化提示词：<agent>/<task>.<version>.md
│   │   └── workers/               # celery_app.py, tasks/*.py, beat_schedule.py
│   └── tests/
│       ├── unit/                  # 解析器、去重、评分、热度公式
│       ├── fixtures/sources/      # 每个信源至少一份验收样本
│       ├── integration/           # 流水线集成（testcontainers 或本地 compose）
│       └── e2e/                   # Agent 端到端回归
├── frontend/                      # Next.js（App Router）
├── scripts/
│   ├── init_db.py                 # 执行 schema.sql / alembic upgrade
│   ├── seed_sources.py            # 写入 sources.md 中一期 15 个信源
│   ├── source_healthcheck.py      # 信源上线前逐个验证
│   └── eval_regression.py         # 跑评估集并对比
└── deploy/
    ├── docker-compose.yml
    ├── .env.example
    └── Dockerfile.{api,worker,frontend}
```

---

## 4. 技术栈落地

| 层级 | 选型【既定】 | 落地要点【建议】 |
|---|---|---|
| 后端 | Python + FastAPI | Python 3.12；依赖管理用 uv 或 Poetry（二选一，待确认）；SQLAlchemy 2.x + Alembic |
| Agent | 自定义 Agent Loop | 统一 `AgentLoop` 类：输入 `AgentContext`，输出结构化 `AgentResult`，内部只处理单节点 |
| 编排 | LangGraph | 用 `StateGraph` + `Send` 做并行扇出；`interrupt_before` 实现人工抽检；Postgres checkpointer |
| LLM | GPT / Claude / DeepSeek | 按任务路由（见 6.10），模型名全部配置化，不写死在代码中 |
| 数据库 | PostgreSQL 15+ | 扩展 pgvector、pg_trgm；若中文全文检索需要分词扩展见 Q3 |
| 向量检索 | pgvector，1024 维 | 所有 `vector(1024)` 字段由统一常量 `EMBEDDING_DIM` 派生于迁移脚本，换模型时同步改并重建 HNSW 索引 |
| 抓取 | feedparser / trafilatura / Playwright | RSS 优先；HTML 用 trafilatura 提正文；仅 JS 渲染页面用 Playwright（受控频率） |
| 搜索 | 搜索 API | 三期再定具体供应商，封装为 `SearchProvider` 接口 |
| 趋势 | pandas + BERTopic / HDBSCAN | 每日指标用 pandas 聚合；话题聚类用 BERTopic，结果写回 `topics(origin='discovered')` |
| 对象存储 | S3 兼容 | 开发用 MinIO，生产可换云 S3；桶私有，生命周期策略待定 |
| 工具协议 | MCP | 三期把内部工具以 MCP Server 形式暴露，供外部 Agent 调用 |
| 异步任务 | Celery + Redis + Celery Beat | 队列按任务类型拆分（见第 8 章） |
| 前端 | React + Next.js | App Router + TypeScript；图表库待定（见 Q13） |
| 可观测性 | Langfuse | 每次 `agent_runs` 记录 `langfuse_trace_id`，节点/LLM 调用为 span；记录 token 与成本 |

**Embedding 约束【既定】**：使用支持中英文混合检索的模型（建议 bge-m3，1024 维）。更换模型时必须同步修改所有 `vector(1024)` 字段并重建索引。落地时在 `app/core/embeddings.py` 中暴露模型标识与维度，并提供 `scripts/reindex_embeddings.py`。

> 落地现状（2026-12-16）：`EmbeddingClient` 支持三种接入——`local_onnx`（本地 ONNX Runtime CPU 直接加载模型目录，当前使用 ModelScope 下载的 `D:/models/bge-m3`，容器内经 compose 只读挂载到 `/models/bge-m3`）、`openai_compatible`/`ollama`、`tei`；维度由 `EMBEDDING_DIM=1024` 强校验。`scripts/reindex_embeddings.py` 已实现（默认只补 `embedding IS NULL` 或 `embedding_model` 不一致的 chunk，支持 `--all`/`--limit`/`--dry-run`），更换模型或路径后必须执行以保持向量空间一致。

---

## 5. 数据层与 schema 增补建议

`schema.sql` 是数据层的基线。对照 `CLAUDE.md` 的功能约束逐表核对后，发现以下**缺口或歧义**，建议在开发启动前由人工确认并合入 `schema.sql`（确认前不擅自改表）：

| 编号 | 涉及表 | 问题 | 建议处理【建议】 |
|---|---|---|---|
| S1 | `subscriptions` | `target_type` 允许 `'source'`，但表中没有 `source_id` 列，无法表达「订阅某个信源」 | 增加 `source_id bigint REFERENCES sources(id)`，并加 CHECK：按 target_type 要求对应列非空 |
| S2 | `events` / `knowledge_items` | 约束要求「仅有 T3/T4 来源的事件标记为『待证实』，不得直接写入事实类知识条目」，但表中没有承载该标记的字段 | `events` 增加 `verification_status text DEFAULT 'unverified' CHECK (IN ('unverified','corroborated','confirmed'))`；Knowledge Agent 写入前检查事件是否仅有 T3/T4 来源，若 `kind='fact'` 则拒绝或以 `disputed` 状态写入并注明 |
| S3 | `topic_metrics_daily` / `entity_metrics_daily` / `trend_signals` | 热度公式要求版本化，但指标表没有记录公式版本 | 指标表增加 `heat_formula_version text NOT NULL`；`trend_signals` 可加 `detector_version text` |
| S4 | `entity_metrics_daily` | 相对 `topic_metrics_daily` 缺 `source_count`、`discussion_count`，而热度公式需要来源权重和讨论量 | 补齐这两列，或在文档中明确实体热度只计算可获得的项（不推荐，口径会与主题不一致） |
| S5 | `agent_runs` | 约束要求「每次任务设置 token 预算与最大步数」，表中只有 `token_budget`，无最大步数 | 增加 `max_steps integer`；`agent_steps` 已有 `step_no` 可校验上限 |
| S6 | `articles` | `eval_results` 有 `prompt_version`，但 `articles` 重跑对比只能看到 `model_version` | 增加 `prompt_version text`；`article_chunks` 增加 `embedding_model text` 便于换模型后识别待重建数据 |
| S7 | `article_chunks.tsv` | 中文关键词检索依赖分词，PostgreSQL 默认分词器对中文几乎无效；schema 未声明 `zhparser`/`pg_jieba` | 选项 A：安装中文分词扩展并建对应文本搜索配置；选项 B：应用层用 jieba 分词后写入 `tsv`。见 Q3 |
| S8 | `raw_documents` | 不存正文，正文只在对象存储快照中；分析流水线需回读快照，需明确快照失败时的降级 | 快照上传失败也保留 `raw_meta` 中的摘要/标题保证可降级；不新增列 |
| S9 | `users` | 只有 `email/display_name/role`，无认证字段 | 增加 `password_hash text`、`is_active boolean DEFAULT true`（若采用外部 IdP 则不加 password_hash，见 Q6） |
| S10 | `notifications` | 无投递状态与错误信息，Webhook/邮件失败重试无记录 | 增加 `channel`、`status('pending','sent','failed')`、`error`、`attempt_count`；或新建 `notification_deliveries` 表 |
| S11 | `reports` | 无 `model_version`/`prompt_version`，不便于周报模型重跑对比 | 增加 `model_version`、`prompt_version`（可选，低优先级） |
| S12 | `events` | 「同一事件有 T1 来源时以 T1 为事件主文章」——规则可执行，但事件合并（两个既有事件合并）缺少记录 | 二期再评估是否需要 `event_merges` 审计表 |

> 以上 S1~S10 建议在一期开工前集中确认；S11、S12 可延后到二期。

---

## 6. 核心模块详细设计

> 本章 6.1~6.10 中出现的数值（步数、重试次数、打分权重、阈值、热度系数）均为 **【建议初始值】**，应集中在 `config`（`app/core/config.py` 或 `config/*.yaml`）中管理并带版本号，上线后依据评估数据校准。

### 6.1 Runtime 与 Orchestrator

#### 6.1.1 单节点内的 Agent Loop【建议】

```text
AgentLoop.run(ctx):
  loop step in 1..max_steps:
    1. 预算检查：tokens_used + 预估 > token_budget → 终止（reason=budget_exhausted）
    2. 调 LLM（带该 Agent 的 system prompt + 工具定义 + 压缩后的历史）
    3. 若输出为最终结构化结果（无 tool_call）→ 返回 AgentResult
    4. 若为 tool_call：
       - 权限校验（该 Agent 是否有权调用该工具，参数是否合法）
       - 执行工具（超时控制、异常捕获；只读工具可自动重试，写工具不自动重试）
       - 写 agent_steps(step_no, agent_name, tool_name, input, output, tokens, latency, status)
       - 观察结果回填上下文
  step 用尽 → 终止（reason=max_steps_exceeded）
```

- **终止条件（统一四类）**：任务完成（输出合法结构化结果）、步数耗尽、token 预算耗尽、连续错误达到上限（建议连续 3 次工具错误即失败）。
- **工具权限**：在代码中为每个 Agent 声明工具白名单（见 6.2 各 Agent 的工具清单），Runtime 不信任模型输出的工具名。
- **上下文压缩策略**：当上下文估算 token 超过预算的 70% 时触发——保留 system prompt、原始目标、最近 3 步完整消息，更早的工具观察结果替换为小模型生成的要点摘要（记录压缩前后 token 数到 `agent_steps` 扩展字段或日志）。
- **单步落库**：`agent_steps(run_id, step_no)` 唯一约束保证重试时不重复写。

#### 6.1.2 Orchestrator 设计【建议】

| 项 | 数值/做法 |
|---|---|
| 最大步数 | Orchestrator 自身 6 步；每个 Worker 节点默认 12 步（Collector 抓取型节点 20 步），可按任务类型配置 |
| token 预算 | 按意图模板给默认值（如「每日采集+简报」60k，「周报」120k，「单次完整入库+周报」200k），创建 `agent_runs` 时写入 `token_budget`，可按请求覆盖 |
| 意图识别 | 强模型结构化输出，意图枚举：`collect` / `analyze` / `trend` / `report` / `qa` / `track` / `composite`；复合意图拆成子任务 DAG |
| 任务规划 | 输出 DAG：`{nodes: [{id, agent, action, params, depends_on}], edges}` 写入 `agent_runs.plan`；常见意图走硬编码模板，LLM 只负责填参数，降低不确定性 |
| 失败重试 | LLM 调用：3 次指数退避（1s/4s/16s，仅网络错误、429、5xx）；工具调用：只读 2 次，写操作 0 次（由幂等保证后可重跑）；节点级：失败重试 1 次（从 LangGraph 检查点恢复该节点） |
| 并行与汇总 | 无依赖的子任务用 LangGraph `Send` 并行（如同一批次多篇文章的分析）；有依赖的按 DAG 顺序；汇总节点只合并结构化结果并做一致性检查（如计数、引用存在性） |
| 人工抽检 | `interrupt` 条件（满足任一即中断等待人工）：报告中出现「待证实」事件作为主结论；Review Layer 有 `needs_revision`；周报首次上线前 N 期全量抽检（N 可配置） |
| 断点恢复 | 恢复时从最新 checkpointer 读取状态；Celery 任务以 `agent_run_id` 为幂等键，重复投递不会创建新 run |
| 上下文压缩 | 见 6.1.1 |

#### 6.1.3 `agent_runs` 状态机【建议】

```text
queued → running → succeeded
                 → waiting_review → running（人工通过/修改后继续）→ succeeded
                 → failed（不可恢复错误或重试耗尽）→ running（人工 resume）
                 → cancelled
```

---

### 6.2 各 Agent 设计（输入输出 schema、工具清单、终止条件、提示词要点）

> 所有输出均为严格 JSON（Pydantic 校验，校验失败时把错误回传给模型重试 1 次，再失败则节点失败）。所有结论类字段必须带出处 `article_id` / 证据片段，否则校验不通过。【建议稿，待评审】

#### 6.2.1 Orchestrator Agent

- **输入**：`{goal: str, trigger_type: 'user'|'schedule'|'subscription', context: {date_range?, topic?, entities?, budget?}}`
- **输出**：
  ```json
  {
    "intent": "composite",
    "plan": {
      "nodes": [
        {"id": "n1", "agent": "collector", "action": "collect", "params": {"sources": ["arxiv_cs_ai", "..."], "since": "2026-12-07"}, "depends_on": []},
        {"id": "n2", "agent": "analyst", "action": "analyze_batch", "params": {"raw_document_ids": "$n1.new_document_ids"}, "depends_on": ["n1"]},
        {"id": "n3", "agent": "knowledge", "action": "ingest", "params": {}, "depends_on": ["n2"]},
        {"id": "n4", "agent": "trend", "action": "weekly_trends", "params": {"topic": "AI Agent"}, "depends_on": ["n3"]},
        {"id": "n5", "agent": "report", "action": "weekly_report", "params": {"topic": "AI Agent"}, "depends_on": ["n4"]}
      ]
    },
    "token_budget": 200000,
    "max_steps": 120,
    "requires_human_review": true
  }
  ```
- **可用工具**：只读查询类——`get_sources`, `get_recent_stats`, `search_knowledge`, `get_topic_by_name`；不直接写数据层。
- **终止条件**：输出合法 plan 即止；最多 6 步。
- **系统提示词要点**：你是任务规划器；只输出 JSON；只能从给定 intent 枚举与模板中选择；不得编造信源、主题或实体，不确定的用查询工具确认；时间范围按 `context` 或当前日期计算并回显。

#### 6.2.2 Collector Agent

- **职责**：按信源清单抓取（RSS/API/网页/Playwright），正文提取，四级去重的前三级（URL 规范化、内容哈希、SimHash），正文快照写对象存储，创建 `raw_documents` 与 `crawl_runs`。**不调用 LLM**（清洗与标题提取可选用小模型，默认不用）。
- **输入**：`{source_ids?: [int], since?: datetime, max_items?: int, run_goal?: str}`
- **输出**：
  ```json
  {
    "crawl_run_ids": [101, 102],
    "new_document_ids": [9001, 9002],
    "duplicates_skipped": 12,
    "failures": [{"source_id": 4, "reason": "http_403"}]
  }
  ```
- **抓取合规（硬约束）**：请求前检查 robots.txt（按域名缓存，默认 24h）；按域名限速（建议默认：同一域名并发 1、请求间隔 ≥ 1s，RSS 类 ≥ 2s）；User-Agent 形如 `AIRadarBot/0.1 (+<项目主页或联系邮箱，待提供>)`；连续失败达到阈值（建议 5 次）自动置 `sources.enabled=false` 并触发告警。
- **去重规则（四级）**：
  1. URL 规范化（去 utm_* 等追踪参数、统一 https、去尾斜杠、小写 host）→ `sha256` 写入 `url_hash`，冲突即跳过。
  2. 正文规范化后 `sha256` → `content_hash`，命中已有则新建 `raw_document` 但跳过后续分析（或直接记为重复，待确认 Q14）。
  3. SimHash（64 位，海明距离阈值建议 ≤ 3 判近重复），仅在同时间窗口（建议 7 天）内比较。
  4. 向量相似度（在 Analyst/Knowledge 阶段，chunk 向量余弦相似度 ≥ 阈值建议 0.95 判重复并设置 `articles.duplicate_of`）。
- **可用工具**：`fetch_source_feed`, `fetch_page`, `robots_check`, `compute_hashes`, `save_snapshot`, `upsert_raw_document`, `finalize_crawl_run`。
- **终止条件**：分配的信源全部处理完，或 step 达上限；单个信源失败不影响其他信源（记录 `crawl_runs.status='failed'` 与 `error`）。
- **系统提示词要点**：你是采集调度器；不生成或改写事实内容；失败时如实记录原因，不重试被 robots 禁止的路径。

#### 6.2.3 Analyst Agent

- **职责**：对单篇 `raw_document` 执行：正文读取（快照）→ 粗筛 → 分类 → 忠实摘要与要点（附证据）→ 实体与关系抽取 → 重要性/新颖度/可信度评分 → 分块与向量化 → 写 `articles`、`article_chunks`、`entities`、`article_entities`、`entity_relations`、`article_topics`。
- **输入**：
  ```json
  {"raw_document_id": 9001, "source": {"id": 1, "name": "arXiv cs.AI", "credibility_tier": 1, "source_weight": 1.0, "store_full_text": false},
   "existing_candidates": {"similar_article_ids": [], "related_entities": [{"id": 12, "canonical_name": "LangGraph"}]}}
  ```
- **输出**：
  ```json
  {
    "article": {
      "title": "...", "author": "...", "published_at": "2026-12-13T00:00:00Z",
      "summary": "...", "summary_zh": "...",
      "key_points": [{"point": "...", "evidence": "原文片段"}],
      "category": "paper", "tags": ["agent", "rag"],
      "importance_score": 78.0, "novelty_score": 65.0, "credibility_score": 95.0,
      "final_score": 78.35, "model_version": "...", "prompt_version": "analyst.summary.v1"
    },
    "entities": [{"name": "LangGraph", "type": "technology", "role": "subject", "mention_count": 3, "confidence": 0.9}],
    "relations": [{"subject": "LangChain", "predicate": "released", "object": "LangGraph", "article_id": 9001, "confidence": 0.85}],
    "topics": [{"slug": "agent-frameworks", "score": 0.82}],
    "dedup": {"duplicate_of_article_id": null, "max_similarity": 0.71}
  }
  ```
- **两步模型调用（成本控制）**：
  - 粗筛：小模型，输入标题+首段/摘要，输出 `{is_ai_relevant: bool, quality_hint: 0-100}`；明显无关或低质（如广告、招聘）直接 `status='rejected'`，不进入深度分析。
  - 深度分析：摘要与要点用中等/小模型；实体关系抽取与评分可用同一调用完成。仅 `final_score ≥ 阈值` 才做实体关系与主题归并（见 6.4）。
- **忠实性硬约束**：`key_points[].evidence` 必须是原文中可定位的片段（做子串校验或模糊匹配校验，不通过则丢弃该要点并记录）；摘要不得引入原文没有的事实；提示词中明确「不确定就少写」。
- **可用工具**：`get_raw_document`, `get_snapshot_text`, `llm_classify`, `llm_summarize`, `llm_extract`, `lookup_similar_chunks`, `resolve_entities`, `save_article`, `save_chunks`, `save_entities_and_relations`。
- **终止条件**：单篇处理完成（入库或标记 rejected/duplicate）；单篇 step 上限 8；LLM JSON 校验重试 1 次后失败，该篇标记失败等待重试。
- **系统提示词要点**：你是 AI 资讯分析员；只依据给定原文作答；每个要点附原文证据；分类只能取 `articles.category` 枚举值；实体名用原文出现形式并给出规范化名；评分按量表逐项给分并给出一句话理由（写入 `raw_meta` 或审计字段）。

#### 6.2.4 Knowledge Agent

- **职责**：文章入库后的知识层工作：事件聚类与合并、主题归并、实体归一与合并、向量入库、`knowledge_items` 沉淀与时效/冲突处理。
- **输入**：`{article_ids: [int], run_goal?: str, mode: 'ingest'|'update'|'reconcile'}`
- **输出**：
  ```json
  {
    "events": [{"event_id": 55, "action": "created|merged", "article_ids": [9001, 9002], "canonical_article_id": 9001}],
    "knowledge": [{"knowledge_item_id": 301, "kind": "fact", "title": "...", "status": "active", "citations": [{"article_id": 9001, "chunk_id": 7701, "quote": "..."}]}],
    "conflicts": [{"existing_id": 280, "new_id": 301, "resolution": "superseded", "reason": "..."}],
    "unverified_events": [56]
  }
  ```
- **事件聚类规则【建议】**：
  - 新文章与已有活跃事件（`last_seen_at` 在 7 天内）比较：向量余弦相似度 ≥ 0.85 且标题/实体重叠度达阈值 → 归入该事件；否则新建事件并以其首个 chunk 向量均值作为 `centroid`；事件向量中心随新文章增量更新。
  - 同一事件出现 T1 来源时，`canonical_article_id` 切到 T1 文章（若有多篇 T1，取最早或权重最高，规则待确认）。
  - 事件 `source_count`、`article_count` 随归并更新；`first_seen_at`/`last_seen_at` 取文章发布时间极值。
  - **待证实**：事件下所有文章的来源均为 T3/T4 → `verification_status='unverified'`，禁止写入 `kind='fact'` 的知识条目（仅可写 `summary` 且标注待证实，或 `disputed`）。
- **知识时效管理【既定】**：`active / outdated / superseded / disputed` 四状态；新证据到来时由本 Agent 判定冲突与更新：
  - 新条目与既有条目主题/实体相同且语义矛盾 → 新条目 `active`，旧条目 `superseded` 且 `supersedes_id` 指向旧条目；或双方证据强度不足时都标 `disputed`（规则见 6.6）。
  - 过期时间到达或出现更新的时间线事件 → `outdated`。
  - 更新 `updated_at`，必要时写 `valid_to`。
- **实体归一**：精确匹配 `canonical_name` → 别名匹配 → 向量相似 + 强模型判定（仅对 bundle 内新实体调用，避免逐个调用）；合并时保留 `merged_into` 指向。
- **可用工具**：`search_similar_events`, `create_or_merge_event`, `search_similar_entities`, `create_or_merge_entity`, `search_knowledge`, `write_knowledge_item`, `update_knowledge_status`, `link_citations`, `assign_topics`。
- **终止条件**：本批文章全部有 `event_id`、高分文章的相关知识条目已处理；step 上限 20。
- **系统提示词要点**：你是知识管理员；每条知识必须有至少 1 条 `knowledge_citations`，否则不得入库；不得把仅有 T3/T4 来源的内容写成事实；冲突时优先给出现有来源等级更高、时间更新的一方；输出冲突判定理由。

#### 6.2.5 Trend Agent

- **职责**：计算每日热度指标（`topic_metrics_daily`、`entity_metrics_daily`），采集 `external_signals`（GitHub stars/forks、HN 分数与评论数等），识别 trend_signals（emerging / surging / declining / co_occurrence），用强模型生成趋势解读（必须附证据）。
- **输入**：`{period_start, period_end, topic?: str, entity_ids?: [int], formula_version: 'heat_v1'}`
- **输出**：
  ```json
  {
    "metrics_written": {"topic_days": 42, "entity_days": 310},
    "signals": [{"trend_type": "emerging", "topic_slug": "agent-memory", "period_start": "...", "period_end": "...", "strength": 0.87, "explanation": "...", "evidence": [{"article_id": 9001, "event_id": 55}]}],
    "evidence_article_ids": [9001, 9005]
  }
  ```
- **热度公式【既定结构 + 建议系数/版本】**：
  `heat = a·ln(1 + 事件数) + b·Σ(来源权重) + c·star增速(7天) + d·讨论量`
  - 版本 `heat_v1` 建议系数：`a=12, b=15, c=4, d=2`；其中 `star增速(7天)` 取 `github_stars_delta`（7 天新增 star 数除以 100 后取 `ln(1+x)` 归一化，避免大仓库支配），`讨论量` 取 HN 点数+评论数等的 7 天累计除以 100 后 `ln(1+x)`。具体归一化方式属公式一部分，需评审确认（Q5）。
  - **以事件而非文章计数**【既定】：`event_count` 只统计事件；`article_count` 仅辅助展示，不进入公式。
  - 系数与版本写配置；指标行记录 `heat_formula_version`。
  - 指标按日重算幂等（`PRIMARY KEY (topic_id, metric_date)` upsert），支持回溯重算最近 N 天（默认 14 天）。
- **信号判定阈值【建议初始值】**：
  - `emerging`：话题近 7 天 `event_count ≥ 3`，且此前 30 天事件数 ≤ 1，或由 BERTopic 发现的新簇（`topics.origin='discovered'`, `status='candidate'`）。
  - `surging`：`heat_score` 7 日增长率 ≥ 100%，且至少 1 个 T1/T2 来源的事件数 ≥ 2，或 z-score ≥ 2。
  - `declining`：连续 3 天 `growth_rate_7d ≤ -40%` 且此前达到过 surging 阈值。
  - `co_occurrence`：同一事件/7 日窗口内两个实体共同出现次数 ≥ 3 且超出基线（关联规则提升度 > 1.5）。
- **证据约束【既定】**：`trend_signals.evidence` 非空且 `article_id` 必须存在于库中；解释文本由强模型基于「指标 + 证据文章摘要」生成，不得引入证据之外的事实。
- **可用工具**：`query_metrics`, `compute_heat`, `write_daily_metrics`, `fetch_github_repo_stats`, `fetch_hn_item`, `cluster_topics`, `detect_signals`, `write_trend_signal`, `get_evidence_articles`。
- **终止条件**：指定周期的指标写完、信号与解读完成；step 上限 15。
- **系统提示词要点**：你是趋势分析师；所有结论必须引用 evidence 中的 article_id，用 `[article_id]` 标注；数值一律来自工具返回值，不得估算；证据不足时输出「证据不足，不作判断」。

#### 6.2.6 Report Agent

- **职责**：生成单条资讯解读、每日简报、每周周报、专题综述；带编号引用 `[1][2]` 写入 `report_citations`；生成后进入 `reviewing` 由 Review Layer 检查。
- **输入**：`{report_type: 'daily'|'weekly'|'topic'|'custom', period_start, period_end, topic_id?, focus?: str, run_goal?: str}`
- **输出**：
  ```json
  {"report_id": 88, "report_type": "daily", "title": "...", "content_md": "...", "citations": [{"ref_no": 1, "article_id": 9001}, {"ref_no": 2, "article_id": 9005}], "status": "reviewing"}
  ```
- **内容结构【建议】**：
  - 每日简报：今日要闻（Top 3~5，按 `final_score` + 事件热度）、分领域速览（论文/模型/开源/产品/融资/政策）、值得关注的趋势信号、待证实信息单列区块、引用列表（原文链接）。
  - 每周周报：本周综述、Top 事件与解读、趋势（新兴/飙升/衰退，附证据）、实体动态（模型/公司/开源项目）、下周关注、引用列表。
  - 专题报告：按主题筛选文章与事件，时间线 + 演进脉络 + 对比。
- **引用硬约束**：正文中的 `[n]` 必须在 `report_citations` 有对应行且 `article_id` 存在；Review Layer 校验引用编号连续且无悬空引用。
- **可用工具**：`get_articles_for_period`, `get_top_events`, `get_trend_signals`, `get_knowledge_items`, `llm_write_report`, `save_report`, `link_report_citations`。
- **终止条件**：报告保存为 `reviewing`；step 上限 10。
- **系统提示词要点**：你是 AI 资讯编辑；中文输出，忠实转述不夸大；每个事实性句子附 `[n]` 引用；T3/T4 单独来源写入「待证实」区块并注明来源等级；不得编造数据、日期、引用。

#### 6.2.7 Reviewer Agent（Review Layer）

- **职责**：对 `articles`、`knowledge_items`、`reports`、`trend_signals` 做规则 + LLM 双通道校验，结果写 `reviews`：
  - `fact_check`（LLM）：摘要/知识/报告内容对照引用原文是否被支持；
  - `citation_check`（规则 + LLM）：引用存在、编号连续、证据片段匹配、`knowledge_citations` 非空；
  - `dedup_check`（规则）：重复文章/重复事件/重复知识条目检测；
  - `human_review`：人工抽检入口，通过 `waiting_review` 状态与前端审核页。
- **输入**：`{target_type, target_id, check_types: ['fact_check','citation_check']}`
- **输出**：`{"verdict": "pass|fail|needs_revision", "checks": [{"check_type": "fact_check", "verdict": "pass", "issues": [{"field": "key_points[1]", "problem": "...", "suggestion": "..."}]}]}`
- **规则**：`fail` 时目标状态置为 `rejected`（文章）或退回 `draft`（报告）；`needs_revision` 时把 issues 回传 Report/Knowledge Agent 进行一轮修订（最多 1 轮）。
- **可用工具**：`get_review_target`, `get_citations_with_text`, `llm_verify`, `save_review`, `update_target_status`。
- **终止条件**：所有请求的 check_type 完成；step 上限 8。
- **系统提示词要点**：你是事实核查员；只判断给定主张是否被给定原文支持，不做外部知识推理；给出逐条问题定位与最小修改建议；判决只能取 pass/fail/needs_revision。

---

### 6.3 去重与事件聚类参数汇总【建议】

| 层级 | 方法 | 字段 | 阈值/规则 |
|---|---|---|---|
| L1 | URL 规范化 + SHA-256 | `raw_documents.url_hash` | 完全一致即重复 |
| L2 | 正文规范化 + SHA-256 | `raw_documents.content_hash` | 完全一致即重复 |
| L3 | SimHash 64 位 | `raw_documents.simhash` | 海明距离 ≤ 3，窗口 7 天 |
| L4 | Chunk 向量余弦相似度 | `article_chunks.embedding` | ≥ 0.95 判重复，写 `articles.duplicate_of` |
| 事件归并 | 事件向量 + 实体/标题重叠 | `events.centroid` | 余弦 ≥ 0.85 且重叠度达标（阈值需用样本校准） |

---

### 6.4 评分量表与阈值【建议，待评审】

三项分数均为 0~100：

**重要性 `importance_score`**（锚点分档）：

| 分档 | 含义 | 示例 |
|---|---|---|
| 81~100 | 行业级重大事件 | 头部实验室发布新一代旗舰模型；重大监管落地 |
| 61~80 | 重要进展 | 主流开源模型/框架大版本发布；大额融资；高影响论文 |
| 41~60 | 常规更新 | 常规版本迭代、普通论文、产品小更新 |
| 21~40 | 低影响 | 教程、观点、二手转载 |
| 0~20 | 噪音 | 广告、招聘、与 AI 无关 |

**新颖度 `novelty_score`**：相对库内已有事件/知识的新增程度。无相似已有内容 81~100；有相近事件但有关键新信息（新模型/新数据/新结论）61~80；重复报道 21~40；纯转载 0~20。参考工具返回的最近邻相似度。

**可信度 `credibility_score`**：来源等级基准 + 佐证修正：T1 基准 95、T2 基准 75、T3 基准 55、T4 基准 45；同一事件有 ≥2 个独立 T1/T2 来源 +5；仅有 T3/T4 来源且无一手佐证上限 60。

**综合分**：`final_score = 0.45·importance + 0.30·novelty + 0.25·credibility`（权重可配置、记录版本）。

**阈值与流转**：

| final_score | 处理 |
|---|---|
| < 40 | 粗筛后仅存元数据与一句话摘要，`status='rejected'`，不进入深度分析 |
| 40~59 | 入库展示，不做实体关系与知识沉淀 |
| 60~74 | 完整分析 + 实体/主题 + 进入日报候选 |
| ≥ 75 | 重点推荐 + 知识沉淀 + 可触发订阅推送（`subscriptions.min_score` 默认 60） |

---

### 6.5 检索与问答【既定方向 + 建议实现】

- **混合检索**：`article_chunks` 上向量检索（HNSW `vector_cosine_ops`，top-k 建议 30）+ 关键词检索（`tsv` GIN，top-k 建议 30），用 RRF（Reciprocal Rank Fusion，k=60）融合取 top 8~10；知识库问答同时检索 `knowledge_items`（`status='active'`）。
- **过滤**：支持按日期、分类、信源、主题、实体、最低 `final_score` 过滤；只检索 `articles.status IN ('analyzed','reviewed')` 且 `duplicate_of IS NULL`。
- **问答（RAG）**：强模型基于检索片段生成回答，每句结论附 `[n]` 引用，返回 `citations: [{ref_no, article_id, title, url, chunk_id}]`；无足够证据时明确回答「知识库中没有足够信息」；默认流式（SSE）输出。
- **中文分词**：依赖 S7/Q3 的确认。

---

### 6.6 知识冲突与时效判定【建议，细化既定四状态】

| 场景 | 判定方式 | 处理 |
|---|---|---|
| 新知识与旧知识指向同一实体/主题且语义矛盾 | LLM 判定 + 来源等级/时间比较 | 新证据来源等级高或时间更新 → 新 `active`、旧 `superseded`（`supersedes_id`）；否则新条目 `disputed` |
| 双方证据强度相当且互相矛盾 | 来源等级相同、时间接近 | 双方均 `disputed`，在知识条目中注明争议点与各方出处 |
| 出现更新的时间线事件取代旧事实（如「最新版本」） | 实体版本类事实 | 旧 `outdated`，`valid_to` 置为变更时间 |
| 到期失效 | `valid_to` 到期 | 定时任务标记 `outdated` |
| 仅有 T3/T4 来源 | 来源等级检查 | 不得写 `fact`；已有 `fact` 若被撤回/质疑 → `disputed` |

所有状态变更记录原因与触发证据（写入知识条目元数据或审计日志），旧版本保留不物理删除。

---

### 6.7 模型路由与成本【既定原则 + 建议映射】

| 任务 | 模型档位 | 说明 |
|---|---|---|
| 粗筛、无关判定 | 小 | 单次输入截断到标题 + 首 300 字 |
| 摘要/要点、分类、翻译（summary_zh） | 小~中 | 批量合并请求，配合缓存 |
| 实体关系抽取、重要性评分 | 中 | 仅 `final_score` 过阈值的文章 |
| Orchestrator 规划、趋势解读、周报/专题报告、问答、事实核查、冲突判定 | 强 | 带证据上下文 |

- 模型名通过环境变量/配置映射：`LLM_SMALL`、`LLM_MEDIUM`、`LLM_STRONG`（具体选型见 Q2）。
- Token 预算在 `agent_runs.token_budget` 落库，每步累计 `tokens_used` 与 `cost_usd`（按模型单价表配置）。
- 每次 LLM 调用写 Langfuse span，并记录 `model_version`、`prompt_version` 到产出记录。
- 价格表可能变化，单价放在配置文件中并注明更新日期（不写死在代码）。

---

### 6.8 可观测性【既定 + 建议】

- Langfuse：`agent_run` 对应一个 trace，节点为 span，LLM 调用为 generation（含 token、成本、prompt 版本）。
- 关键业务指标日志：每源抓取成功率、每小时处理文章数、单篇平均 token/成本、各 Agent 失败率、Review 通过率。
- 失败信源自动停用并告警（渠道见 Q10），记录 `sources.last_status` 与 `consecutive_failures`。
- 轨迹埋点的具体位置、字段与评估用途见 6.9；已审核通过的 T-01~T-24 为正式埋点规范，随对应里程碑实现与验收。

### 6.9 Langfuse 轨迹埋点规范（2026-12-14 审核通过并入）【既定】

**上游约束【既定】**：项目关键节点进行轨迹埋点，先列出符合 Langfuse 评估的轨迹位置信息进行人工审核，符合条件后并入项目规范。

**审核状态**：✅ 已审核通过（2026-12-14，Q19：T-01~T-24、命名约定、评估对接映射**全部采纳**，无调整、无驳回）。详细字段与级别以 `docs/langfuse-trace-points.md` 为准，该文件是本节的规范附件；需求追踪矩阵对应 `NFR-OBS-01`（接入）/ `NFR-OBS-02`（清单审核并入，已完成）/ `NFR-OBS-03`（埋点实施）。

**规范维护流程【既定】**：

1. **变更先行**：新增/修改关键节点或埋点字段时，先更新 `docs/langfuse-trace-points.md` 并重新提交人工审核，审核通过后方可回写本节。
2. **实施与验证**：各埋点随对应里程碑实现。验收项：标记「必填」的条目全部落地；每个 `agent_step` 与 Langfuse generation 可互相定位；`agent_runs.langfuse_trace_id` 非空；token 与成本与 `agent_runs.tokens_used` / `cost_usd` 口径一致；必填字段齐全。
3. **已驳回条目**移入清单「已驳回」区并记录原因，不得实现。
4. **同步矩阵**：埋点实现进度在需求追踪矩阵 `NFR-OBS-03` 行及对应需求行备注中增量更新。

**已批准的轨迹埋点（T-01~T-24，共 24 项）**：

| 级别 | 数量 | 编号 | 要求 |
|---|---|---|---|
| 必填 | 17 | T-01~T-06、T-08~T-10、T-12~T-15、T-17~T-20 | 对应里程碑必须实现并通过验收 |
| 建议 | 6 | T-07、T-11、T-16、T-21~T-23 | 随对应里程碑实现，可按资源抽样 |
| 可选 | 1 | T-24 | 按需采样实现 |

| 分组 | 已批准轨迹位置（编号） | 时机 | 主要评估/观测用途 |
|---|---|---|---|
| Agent 运行骨架 | T-01 运行根 trace、T-02 Orchestrator 规划、T-03 Agent Loop 单步、T-04 LLM 调用、T-05 预算/终止/异常事件 | 任务开始/每步/每次 LLM 调用/预算或异常触发 | 全链路追踪、Token、成本、失败率 |
| 采集 | T-06 单信源抓取、T-07 去重过滤 | 每次 `crawl_run` 结束/重复命中 | 采集成功率、去重命中分布、结构变化告警证据链 |
| 分析 | T-08 粗筛、T-09 深度分析（分类/摘要/要点/评分）、T-10 证据片段校验、T-11 实体与关系抽取 | 每篇候选/深度分析/分析完成/高分文章 | 摘要忠实度、分类准确率、证据可定位率、实体抽取 F1 |
| 知识 | T-12 事件聚类/归并、T-13 知识条目写入（含待证实规则）、T-14 知识冲突/时效判定 | 文章归入或新建事件/写入前/冲突或状态变更 | 聚类质量、待证实规则执行审计、冲突判定抽检 |
| 质量与产出 | T-15 Reviewer 校验、T-16 趋势指标计算与信号检测、T-17 趋势解读、T-18 报告生成与引用挂载、T-19 检索问答、T-20 人工审核评分回写 | 校验完成/批处理/解读生成/报告完成/每次请求/人工提交审核 | 引用正确率、问答引用正确率、人工标注一致性、趋势证据性 |
| 支撑 | T-21 通知投递、T-22 Celery 任务执行、T-23 评估回归、T-24 外部信号采集 | 投递/任务开始与结束/回归批次/每轮采集 | 推送可靠性、幂等跳过率、回归对比、外部信号完整性 |

**命名约定（已审核）**：`trace`（一次 `agent_run`）/ `span`（节点、工具调用、处理阶段）/ `generation`（单次 LLM 调用）/ `event`（瞬时标记）/ `score`（质量评分回写）；trace 命名 `run:{run_id}:{intent}`，span 命名 `{agent}.{action}`，generation 命名 `{agent}.{task}`；通用 metadata 含 `run_id`、`step_no`、`agent_name`、`model_version`、`prompt_version` 及涉及的版本号；通用观测字段 `tokens_in/out`、`cost_usd`、`latency_ms`、`status`（与 `agent_steps` 同口径）；每条 `agent_steps` 通过 `run_id + step_no` 与 span/generation 对应。

**与 Langfuse 评估（LLM-as-judge / 人工标注）的对接原则（已审核）**：

- 评估对象以「产出」为中心：摘要与要点在深度分析 generation（T-09，必要时 T-10）上挂载忠实度评估；报告（T-18）与问答（T-19）在生成 generation 上挂载引用正确率评估；Reviewer（T-15）挂载引用正确率规则/LLM 评估；人工抽检结果（T-20）以 score 形式回写对应 trace（如 `human_faithfulness`、`human_citation_accuracy`、`human_importance_rank`）。
- 送入评估器的数据只包含摘要/要点/引用与对应原文证据片段，不外传与评估无关的内部字段。
- 埋点输入输出需脱敏：不记录 API Key、Cookie、完整响应头；正文片段按合规边界（Q16）控制长度；用户标识只记录 `user_id`。
- 采样：一期默认全量记录 Agent 运行与 LLM 调用；高频只读检索类 span 可抽样（T-19 检索 span、T-24 按需采样）。
- 离线评估集回归（`eval_cases` / `eval_results`，T-23）与在线 Langfuse 评估共用同一套指标定义，结果分别落库与落 Langfuse，不互相替代；更换模型或提示词仍必须跑离线回归。

---

## 7. FastAPI 接口清单

【建议】统一前缀 `/api/v1`，JSON；列表接口统一 `page/page_size`（或游标），统一错误结构 `{code, message, detail}`。鉴权：Bearer JWT（除登录与健康检查外）。

### 7.1 任务与 Agent 运行

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/runs` | 创建任务（`goal`, `trigger_type`, `token_budget?`, `max_steps?`）→ 返回 `run_id`，异步入队 |
| GET | `/runs` | 任务列表（状态、时间筛选） |
| GET | `/runs/{id}` | 任务详情（plan、状态、token/成本、错误） |
| GET | `/runs/{id}/steps` | `agent_steps` 列表（含工具调用输入输出，敏感字段脱敏） |
| GET | `/runs/{id}/stream` | SSE 流式输出任务进度与 Agent 文本 |
| POST | `/runs/{id}/cancel` | 取消任务 |
| POST | `/runs/{id}/resume` | 从检查点恢复 / 人工审核通过后继续 |

### 7.2 资讯、检索与问答

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/articles` | 资讯流：`category, source_id, topic_id, entity_id, date_from, date_to, min_score, q, status, page` |
| GET | `/articles/{id}` | 文章详情：摘要、要点与证据、实体、所属事件、引用报告、原文链接 |
| POST | `/search` | 混合检索：`query, filters, top_k` → 片段与文章 |
| POST | `/qa` | 检索问答：`question, filters, stream` → 回答 + 引用列表（支持 SSE） |

### 7.3 知识库、实体与主题

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/knowledge` | 知识条目列表（kind、status、entity/topic 筛选） |
| GET | `/knowledge/{id}` | 详情 + `knowledge_citations`（含原文链接） |
| GET | `/entities` / `/entities/{id}` | 实体列表/详情（别名、外部 ID、关联文章与关系） |
| GET | `/entities/{id}/relations` | 关系列表（按方向、predicate 筛选） |
| GET | `/topics` / `/topics/{id}` | 主题列表/详情 |
| GET | `/graph` | 图谱子图查询：`entity_id, topic_id, depth, limit` |

### 7.4 趋势

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/trends/overview` | 概览：热门主题/实体、最新信号 |
| GET | `/trends/signals` | 信号列表：`trend_type, period, topic_id, entity_id` |
| GET | `/trends/metrics/topics` | 主题每日指标时间序列 |
| GET | `/trends/metrics/entities` | 实体每日指标时间序列 |

### 7.5 报告、订阅与通知

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/reports` | 报告列表（type、period、status） |
| GET | `/reports/{id}` | 报告详情（Markdown + 引用列表） |
| POST | `/reports` | 请求生成报告（创建任务或直接触发 Report Agent） |
| POST | `/reports/{id}/publish` | 人工审核通过并发布（admin/editor） |
| GET/POST/PATCH/DELETE | `/subscriptions`（含 `/{id}`） | 订阅管理（主题/实体/关键词/信源） |
| GET | `/notifications` | 站内通知列表（`unread=true` 筛选） |
| POST | `/notifications/{id}/read` | 标记已读 |
| POST | `/webhooks/test` | 测试 Webhook 回调（带签名） |

### 7.6 信源、采集、审核与评估

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST/PATCH | `/sources`（含 `/{id}`） | 信源管理（启停、频率、配置） |
| POST | `/sources/{id}/test` | 立即做一次健康检查（robots、可解析性） |
| POST | `/sources/{id}/crawl` | 手动触发单源采集 |
| GET | `/crawl-runs` | 采集运行记录与失败原因 |
| GET | `/reviews/pending` | 待人工审核队列（报告、抽检文章、知识条目） |
| POST | `/reviews` | 提交人工审核结论（写入 `reviews`） |
| GET/POST | `/evals/cases` | 评估用例管理 |
| POST | `/evals/run` | 触发回归评估 |
| GET | `/evals/results` | 评估结果（按 `model_version`/`prompt_version` 对比） |

### 7.7 认证与系统

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/login` | 登录换取 access/refresh token |
| POST | `/auth/refresh` | 刷新 token |
| GET | `/me` | 当前用户信息与角色 |
| GET | `/healthz` / `/readyz` | 存活/就绪检查（数据库、Redis、对象存储、LLM 配置自检） |

---

## 8. Celery 任务拆分、幂等与调度

### 8.1 队列划分【建议】

| 队列 | 用途 | Worker 并发建议 |
|---|---|---|
| `orchestration` | `execute_agent_run`（LangGraph 驱动） | 2 |
| `collect` | 抓取、解析、快照 | 4（受域名限速约束，实际串行于同域名） |
| `analyze` | 粗筛、摘要、抽取、向量化 | 4 |
| `knowledge` | 事件聚类、实体归并、知识更新 | 2 |
| `trend` | 指标计算、信号检测、外部信号抓取 | 2 |
| `report` | 日报/周报/专题生成与通知分发 | 2 |
| `maintenance` | 评估回归、清理、健康检查 | 1 |

### 8.2 任务清单与幂等设计【建议】

| 任务 | 触发 | 幂等键 / 去重方式 |
|---|---|---|
| `execute_agent_run(run_id)` | API / 订阅 / 定时 | 任务开始检查 `agent_runs.status`；LangGraph 检查点恢复；`agent_steps(run_id, step_no)` UNIQUE |
| `dispatch_due_sources()` | Beat 每 5 分钟 | 扫描 `enabled=true` 且到期（`last_fetched_at + fetch_interval_minutes`）的信源，逐源投递 `collect_source(source_id)`；同一 source 用 Redis 锁 `lock:collect:{source_id}` 防并发 |
| `collect_source(source_id)` | 调度 | 新建 `crawl_runs` 前检查是否已有 `running`；`raw_documents.url_hash` UNIQUE + `ON CONFLICT DO NOTHING` |
| `analyze_document(raw_document_id)` | 采集后链式触发 | 以 `raw_document_id` 为键；若已有 `articles.raw_document_id`（UNIQUE）则跳过 |
| `embed_article(article_id)` | 分析后 | `article_chunks(article_id, chunk_index)` UNIQUE，upsert |
| `ingest_knowledge_batch(article_ids)` | 分析批次完成后 | 指定文章集合去重；事件归并前查已有 `event_id` |
| `compute_daily_metrics(metric_date)` | Beat 每日 | 按主键 upsert，可重复执行 |
| `capture_external_signals()` | Beat | 同一 `(entity_id/article_id, signal_type, 日期)` 建议只保留一次或按天 upsert（如需去重可加唯一索引，见 S 清单） |
| `detect_trends(period_end)` | Beat 每日 | 同一 `(trend_type, topic/entity, period_start, period_end)` 先删后写或 upsert |
| `generate_report(report_type, period)` | Beat / API | 同一 `(report_type, period_start, period_end, topic_id)` 若已有未 rejected 的报告则跳过（可配置 force） |
| `deliver_notifications()` | Beat 每 15 分钟 | `notifications.sent_at IS NULL` 才投递；投递前状态置 sending 防重复发送 |
| `healthcheck_sources()` | Beat 每日 | 写健康日志与告警；幂等 |
| `run_eval_regression(model_version, prompt_version)` | 手动 / 模型变更 | 每次运行生成独立批次，结果追加写入 `eval_results` |

通用配置：`acks_late=True`、`task_reject_on_worker_lost=True`、`worker_prefetch_multiplier=1`；任务级重试 `max_retries=3`，指数退避；每次执行记录开始/结束日志到任务表之外的结构化日志（按需再建 `task_logs` 表，不在本期范围）。

### 8.3 定时调度表（Celery Beat）【建议】

时区统一 `Asia/Shanghai`（待确认 Q15）：

| 时间/频率 | 任务 | 说明 |
|---|---|---|
| 每 5 分钟 | `dispatch_due_sources` | 按各信源 `fetch_interval_minutes` 到点触发 |
| 每 15 分钟 | `deliver_notifications` | 站内/邮件/Webhook 投递 |
| 每日 00:30 | `compute_daily_metrics(昨天)` + 回溯重算近 14 天 | 指标以事件为单位 |
| 每日 01:00 | `detect_trends(昨天)` | 生成 trend_signals 与解读 |
| 每日 01:30 | `capture_external_signals`（GitHub stars/forks 等） | GitHub Trending/RSS 信号在采集时同步写入 |
| 每日 07:30 | `generate_report('daily', 昨天)` | 次日晨间可读 |
| 每周一 07:30 | `generate_report('weekly', 上周一~上周日)` | 周报 |
| 每日 06:00 | `healthcheck_sources` | 信源健康检查与页面结构变化检测 |
| 每日 03:00 | 知识条目过期检查（`valid_to` 到期 → outdated） | maintenance |

---

## 9. 认证、多用户与权限

【建议，待确认 Q6】

- 认证方式：邮箱 + 密码登录，JWT（access 短期 30 分钟 + refresh 7 天），密码用 Argon2/bcrypt 哈希；`users` 表增加 `password_hash`、`is_active`（S9）。不开放自助注册，由 admin 创建账号。
- 角色权限（对应 `users.role`: admin / editor / viewer）：

| 能力 | admin | editor | viewer |
|---|---|---|---|
| 查看资讯/知识/趋势/报告/检索问答 | ✓ | ✓ | ✓ |
| 创建任务（抓取、生成报告、趋势分析） | ✓ | ✓ | ✗ |
| 审核通过/驳回报告、人工抽检 | ✓ | ✓ | ✗ |
| 管理订阅与自己的通知 | ✓ | ✓ | ✓（仅本人） |
| 管理信源、评估集、触发回归 | ✓ | ✗ | ✗ |
| 管理用户 | ✓ | ✗ | ✗ |

- 定时任务与系统触发的 `agent_runs` 以 `user_id=NULL` 记录。
- Webhook 出站请求带 HMAC-SHA256 签名与时间戳，接收方可验签（回调规格待确认）。

---

## 10. 前端页面规划

【既定页面】

| 页面 | 路由建议 | 核心功能 | 阶段 |
|---|---|---|---|
| 资讯流 | `/articles` | 列表 + 分类/信源/主题/日期/分数筛选 + 搜索 | 一期 |
| 文章详情 | `/articles/[id]` | 摘要、要点+证据高亮、评分、实体、所属事件、原文链接 | 一期 |
| 知识库检索与问答 | `/qa` | 混合检索、流式问答、引用卡片跳原文 | 一期 |
| 报告列表 | `/reports` | 按类型/时间浏览、Markdown 渲染、引用 [n] 跳转 | 一期（日报） |
| 报告详情 | `/reports/[id]` | 发布/审核操作（editor+） | 一期 |
| 订阅管理 | `/subscriptions` | 订阅 CRUD、通知列表与已读 | 三期 |
| 信源与采集任务 | `/sources` | 信源启停/频率、手动抓取/测试、`crawl_runs` 失败原因 | 一期（基础版） |
| Agent 运行追踪 | `/runs`、`/runs/[id]` | 任务列表、步骤时间线、工具调用、token/成本、SSE 进度 | 一期（基础版） |
| 趋势看板 | `/trends` | 主题/实体热度曲线、新兴/飙升/衰退榜、信号解读与证据 | 二期 |
| 实体与主题图谱 | `/graph` | 实体/主题关系子图、实体详情侧栏 | 三期 |
| 审核台 | `/reviews` | 待人工审核队列、通过/驳回/修改 | 三期（一期可先做报告审核弹窗） |

前端技术建议：Next.js App Router + TypeScript；服务端状态用 TanStack Query；样式与图表库待定（Q13）；SSE 用于任务进度与问答流。

---

## 11. 信源接入与采集稳定性

### 11.1 一期 15 个信源【既定，见 `sources.md`】

arXiv（cs.AI / cs.CL / cs.LG）、Hugging Face Daily Papers、OpenAI News、Anthropic News、Google DeepMind Blog、Hugging Face Blog、GitHub Releases（重点仓库集）、GitHub Trending、机器之心、量子位、TechCrunch AI、Hacker News、Simon Willison's Weblog。

> 注意：`sources.md` 中的地址为「常见公开入口整理」，上线前必须逐个用健康检查脚本验证，不得未经验证直接上线。

> 2026-12-14 全量实测补充（报告见 `docs/source-health-report.json`）：
> - **GitHub Releases**：`github.com/robots.txt` 含 `Disallow: /*.atom$`，`releases.atom` 不允许抓取；经用户确认（`docs/review-decisions.md` Q20）改用 **GitHub REST API**（`fetch_method=github_api`，`GET /repos/{owner}/{repo}/releases`，`GITHUB_TOKEN` 见 `.env.example`）。已配置 Token 验证通过：认证配额 5000 次/小时，抽查 `langchain-ai/langchain`、`langchain-ai/langgraph` 各 5 条、覆盖率 100%。
> - **机器之心**：首页为 JS 渲染壳页（正文约 120 字符），Collector 接入前需 Playwright 渲染或受 robots 允许的专用接口。
> - **Hacker News**：`robots.txt` 为 `Allow: /*.json$` + `Disallow: /`，仅允许 `.json` API 路径；健康检查已实现通配符 robots 匹配。
> - 其余 12 个信源直接验证通过（RSS 可解析、元数据覆盖 100% 或 HTML 正文可提取）；最终全量结果 **14 ok / 1 degraded / 0 blocked / 0 broken**，15 个信源均已启用（`sources.enabled=true`）。

### 11.2 信源适配器【建议】

- 统一接口 `SourceAdapter.fetch(source) -> list[RawItem]`，`RawItem = {url, title, published_at, author?, raw_html?/content?, meta}`。
- 五种 `fetch_method` 对应实现：`rss`（feedparser）、`api`（Hacker News Firebase API 等）、`html`（httpx + trafilatura / 站点专用选择器）、`playwright`（仅必要时）、`github_api`（GitHub API，注意未认证限速与 token 配置）。
- 每个适配器有：独立限速配置、解析器单元测试 + 验收样本（`tests/fixtures/sources/<source>/`，至少 1 份样本，建议含正常与结构变化两份）。
- **页面结构变化检测**：解析结果为空或关键字段缺失率超过阈值（如标题缺失 > 50%）时，把 `crawl_runs.status='partial'` 并产生结构变更告警；连续 N 次（默认 2 次）同因失败升级为信源停用候选。

### 11.3 上线前验证脚本 `scripts/source_healthcheck.py`【建议】

对每个信源输出并落盘报告（JSON + 人类可读表格）：

| 检查项 | 内容 |
|---|---|
| DNS/连通性 | 状态码、响应时间 |
| robots.txt | 目标路径是否允许；User-Agent 是否被明确禁止 |
| 抓取方式 | RSS 是否可解析（条目数、最新条目时间）；API 字段完整性；HTML 是否能提取到标题与正文（长度阈值） |
| 元数据完整率 | title / url / published_at / author 覆盖率 |
| 速率与合规 | 输出建议的限速与 UA |
| 结论 | `ok` / `degraded`（可解析但字段缺失）/ `blocked`（robots 禁止或 403/404）/ `broken` |

验收标准：15 个一期信源全部通过至少 1 次健康检查，且 `seed_sources.py` 写入的配置与检查结果一致。

### 11.4 对象存储快照【建议】

- 桶 `ai-radar-snapshots`（私有）；路径 `raw/{source_id}/{yyyy}/{mm}/{raw_document_id}.{html|json}`。
- 保存原始响应体或提取后的正文（按信源与合规要求，默认保存用于内部核查的最小必要内容）；设置生命周期（如 180 天，待确认 Q16）。
- 不对外暴露任何直链。

---

## 12. 评估与质量体系

### 12.1 评估集 `eval_cases` / `eval_results`【既定 + 建议】

| task_type | 用例内容（建议起始规模） | 指标 | 目标值【建议】 | 触发回归时机 |
|---|---|---|---|---|
| `summary` | 30~50 篇人工核定要点与证据的文章 | 摘要忠实度（抽样人工/LLM 判定幻觉率）；要点证据可定位率 | 忠实度 ≥ 95%（幻觉率 ≤ 5%）；证据可定位率 100% | 更换摘要模型/提示词 |
| `classification` | 100 条标注样本（覆盖 9 类 + other） | 准确率、宏平均 F1 | 准确率 ≥ 90% | 更换分类模型/提示词/类别定义 |
| `entity_extraction` | 50 篇标注实体与关系 | 实体 P/R/F1；关系准确率 | 实体 F1 ≥ 85% | 更换抽取模型/提示词 |
| `important_rank` | 50 组排序标注（Top-10 列表） | 与人工标注的 Spearman 相关 / NDCG@10 | Spearman ≥ 0.7 | 调整评分权重/量表 |
| `dedup` | 100 对（含正负例）文章对 | 精确率、召回率 | P ≥ 95%，R ≥ 90% | 调整阈值/换 Embedding |
| `qa` | 50 个问题 + 标准引用文章 | 引用正确率、无答案问题拒答率 | 引用正确率 ≥ 95% | 更换问答模型/检索策略 |

- 每次更换模型或提示词**必须**跑回归：`scripts/eval_regression.py` 生成 `model_version + prompt_version` 批次，与新结果对比并输出差异报告（写入 `eval_results`）。落地现状（2026-12-16）：脚本已覆盖 `qa`（Recall@K）、`summary`（证据可定位率，`--judge` 追加 LLM 忠实度）、`classification`（`--judge` 重跑比对，accuracy/macro-F1）、`entity_extraction`（实体落地率/关系合法率）、`dedup`（chunk 向量 + L4 阈值，P/R）；指标函数在 `app/services/evaluation.py`；批次对比报告与 CI 门禁待补。
- `eval_cases.input_ref` 指向固定输入（`article_id` 或样本快照），避免原文变更导致评估漂移。

### 12.2 在线质量 `reviews`【既定】

- 自动：每篇 `final_score ≥ 60` 的文章做引用/证据抽查；每份报告发布前全量 `citation_check` + 抽样 `fact_check`；每批事件归并做 `dedup_check`。
- 人工抽检：每日随机抽取 N 篇文章（建议 10 篇，可配置）与全部首期报告进入人工审核队列；`reviewer_type='human'`、`reviewer_id` 记录审核人。
- 质量看板指标：Review 通过率、人工打回率、幻觉问题类型分布、各 Agent 失败率。

### 12.3 成功指标【建议，待确认 Q9】

| 指标 | 目标值 |
|---|---|
| 摘要忠实度 | ≥ 95% |
| 分类准确率 | ≥ 90% |
| 实体抽取 F1 | ≥ 85% |
| 事件聚类纯度 | ≥ 90% |
| 重要性排序与人工标注一致性 | Spearman ≥ 0.7 |
| 问答引用正确率 | ≥ 95% |
| 检索命中率 Recall@10 | ≥ 85% |
| 每日处理量（15 源稳定运行后） | ≥ 200 篇/日（需上线后按实际量校准） |
| 单篇综合处理成本上限 | ≤ 0.2 元/篇（需按模型报价核算） |
| 采集成功率（单源单次） | ≥ 98%，页面结构变化 24h 内告警 |
| 流水线端到端延迟（采集→可检索） | P95 ≤ 15 分钟 |

---

## 13. 测试策略【既定方向 + 落地】

| 层级 | 范围 | 工具/方式 | 通过标准 |
|---|---|---|---|
| 单元测试 | 每个信源解析器（验收样本）、URL 规范化、SimHash、证据片段校验、热度公式、评分计算、引用编号校验、权限矩阵 | pytest + fixtures | 行覆盖核心 pipeline ≥ 80%；每个信源至少 1 个样本通过 |
| 集成测试 | 采集→去重→入库→分块向量化→事件归并→知识沉淀→报告引用全链路（mock LLM 固定响应，真实 Postgres+pgvector+Redis） | docker compose + testcontainers | 每期合并前全绿 |
| Agent 端到端回归 | 最终验收语句「帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报」；固定信源快照 + mock/录制 LLM | `tests/e2e/` + LangGraph 状态断言 | 产出 run=succeeded；文章/事件/知识/报告/引用齐全且引用全部可回溯 |
| 评估回归 | 第 12 章评估集 | `scripts/eval_regression.py` | 不低于基线，任何下降需说明并评审 |
| 信源健康回归 | 定时/手动跑健康检查 | `scripts/source_healthcheck.py` | 一期信源无 `broken` |

CI 建议（待确认托管平台，如 GitHub Actions）：lint（ruff）+ 类型检查（mypy/pyright）+ 单元测试 + 前端 build + 集成测试（compose 服务）。

---

## 14. 部署方案与环境配置

### 14.1 Docker Compose 服务清单【建议】

| 服务 | 镜像/构建 | 端口 | 说明 |
|---|---|---|---|
| `postgres` | `pgvector/pgvector:pg16`（或 pg15+） | 5432（仅内网） | 初始化挂载 `schema.sql`（或 alembic） |
| `redis` | `redis:7-alpine` | 6379（仅内网） | Celery broker/result、缓存、分布式锁 |
| `minio` | `minio/minio` | 9000/9001（控制台仅内网） | S3 兼容对象存储，启动脚本建桶 |
| `api` | `Dockerfile.api` | 8000 | FastAPI（uvicorn/gunicorn） |
| `worker-orchestration` / `worker-collect` / `worker-analyze` / `worker-knowledge` / `worker-trend` / `worker-report` / `worker-maintenance` | `Dockerfile.worker`（按 `-Q` 队列区分） | — | Celery worker |
| `beat` | `Dockerfile.worker` | — | Celery Beat 唯一实例 |
| `frontend` | `Dockerfile.frontend` | 3000 | Next.js |
| `embedding`（可选） | 自托管 bge-m3 推理服务（如 TEI 类方案） | 内网 | 当前默认走**本地 ONNX 模型目录挂载**（`EMBEDDING_MODEL_DIR_HOST=/models/bge-m3` 只读挂载），无需独立服务；Q3 若改为自托管服务再启用 |
| `langfuse`（可选 profile） | Langfuse 自托管或其云服务 | — | 若 Q8 选择云端则无需本服务 |

### 14.2 环境配置与密钥管理【建议】

- 所有配置通过环境变量注入，`.env.example` 列出全部键名（不含真实值），`.env` 不入库（`.gitignore`）。
- 密钥（LLM API Key、数据库密码、MinIO 密钥、JWT Secret、GitHub Token、Webhook Secret、Langfuse Key）生产环境用 Docker secrets / 云密钥管理服务注入，禁止明文提交仓库或打进前端镜像。
- 前端只能使用 `NEXT_PUBLIC_*` 非敏感配置（API 基地址）。
- 配置项分组：`APP_*`、`DATABASE_URL`、`REDIS_URL`、`S3_*`、`LLM_SMALL/MEDIUM/STRONG_{PROVIDER,MODEL,API_KEY,BASE_URL}`、`EMBEDDING_{PROVIDER,MODEL,DIM,MODEL_PATH,MAX_LENGTH,ONNX_THREADS,BASE_URL,API_KEY}`、`LANGFUSE_*`、`JWT_SECRET`、`HEAT_FORMULA_VERSION`、`SCORING_VERSION`、`ALERT_WEBHOOK_URL`、`USER_AGENT`。

### 14.3 初始化流程【建议】

1. `docker compose up -d postgres redis minio`
2. `python scripts/init_db.py`（执行 schema.sql / alembic）
3. `python scripts/source_healthcheck.py` → 人工审阅报告
4. `python scripts/seed_sources.py`（写入 15 个一期信源，验证未通过的标记 `enabled=false`）
5. 启动 api/worker/beat/frontend；创建首个 admin 用户（脚本 `scripts/create_user.py`）。

---

## 15. 里程碑、风险与审核清单（独立文档）

原第 15~17 章已独立为 [docs/IMPLEMENTATION-PLAN.md](docs/IMPLEMENTATION-PLAN.md)，包含：

- 里程碑与排期（阶段 0~3、各期 DoD、总时间线）
- 风险与应对
- 待人工审核确认事项清单（Q1~Q20）

开发进度见 [docs/PROGRESS.md](docs/PROGRESS.md)，遗留问题与后续计划见 [docs/TECHNICAL-DEBT.md](docs/TECHNICAL-DEBT.md)。

---

## 附：文档维护约定

- 本计划随评审结论更新，版本号递增并在文首记录变更摘要。
- `CLAUDE.md`、`schema.sql`、`sources.md` 为上游依据；三者变更时须检查本计划相关章节并同步。
- 所有提示词、评分权重、热度系数、阈值均以配置/版本化文件为准，本计划中的数值为初始建议，实际以评审确认后的配置为执行依据。
- 文档清单与职责：

| 文档 | 职责 | 更新时机 |
|---|---|---|
| `CLAUDE.md` | 项目上游依据（背景、功能、约束、架构） | 需求方更新 |
| `DEVELOPMENT_PLAN.md` | 开发计划基线（架构、数据层、模块设计、接口、任务、测试、部署） | 评审结论或上游变更时 |
| `docs/IMPLEMENTATION-PLAN.md` | 里程碑与排期、风险与应对、待人工审核确认事项清单 | 排期/风险/审核结论变化时 |
| `docs/PROGRESS.md` | 开发进度：阶段状态、已完成项、实测记录、下一步 | **随开发进度增量更新** |
| `docs/TECHNICAL-DEBT.md` | 遗留问题、未实现功能、风险与后续补全计划 | 发现/关闭技术债时 |
| `docs/REQUIREMENT_TRACEABILITY_MATRIX.md` | 需求追踪矩阵：需求 → 设计条款 → 代码/测试产物 → 状态 | **随开发进度增量更新**（每完成一项任务同步状态、产物路径与验证结果） |
| `docs/review-decisions.md` | 人工评审决议记录（Q1~Q20） | 每次评审后追加 |
| `docs/langfuse-trace-points.md` | Langfuse 轨迹埋点候选清单与审核表 | 提交审核、审核通过/驳回、埋点变更时 |
| `README.md` | 项目入口说明（现状、启动方式、目录导航） | 工程结构或启动方式变化时 |
