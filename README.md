# AI Radar：AI 资讯情报智能体

> 由原 LeadPilot（AI 销售与营销智能体）改造而来，项目名为暂定。
> 自动抓取 AI 领域最新资讯（论文、模型发布、开源项目、融资、政策、技术博客），经去重、分类、摘要、实体抽取后沉淀为可检索知识库，并持续产出趋势分析、日报与周报。
> 最终目标：对 Agent 说「帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报」，Agent 自动完成全流程。

## 当前状态（2026-12-16）

| 阶段 | 状态 | 说明 |
|---|---|---|
| 阶段 0：前置确认与工程地基 | ✅ 已完成（2 项受环境限制未验证） | Q1~Q20 评审完成；27 张业务表在 Docker PG 中就绪（Alembic 基线已建立并 stamp）；15 个信源全部启用；后端镜像已构建，postgres/redis/minio/api/worker/beat 容器运行正常；Next.js 前端脚手架构建通过；**LLM/Embedding 冒烟实测 4/4 通过**（DeepSeek `deepseek-flash` 三档 + 本地 ONNX `bge-m3`）；CI 配置已就绪；当前共 168 个单元测试 + 13 个 DB 集成测试（合计 181 passed）与 ruff 通过 |
| 阶段 1：一期 MVP | 🟡 基本完成（Langfuse/认证待补） | **已完成**：Runtime/Agent Loop、LLM 三档客户端、Orchestrator、LangGraph 编排、Collector、**Analyst 分析流水线**、**混合检索（RRF）+ 带引用问答**、**日报/周报 + Reviewer 规则校验**、**articles/sources/reports/reviews/search/qa API**、**前端资讯流/详情/检索问答/报告/信源/运行/审核页面**、**评估集 v1 检索回归**、Celery 任务与 Beat。**未完成**：Knowledge/Trend（二期）、Langfuse 埋点、认证与 RBAC、专题报告/订阅、趋势与图谱前端 |
| 阶段 2：二期 | 🟡 基本完成 | **Knowledge Agent**（事件聚类/归并、主题、实体归一、知识四状态与待证实）、**Trend Agent**（GitHub/HN 外部信号、`heat_v1` 每日指标、四类信号、强模型证据化解读）、**周报趋势章节 + Reviewer LLM fact_check**、知识库/趋势 API 与前端页面；BERTopic 话题发现待补 |
| 阶段 3：三期 | 🟡 基本完成 | **订阅 CRUD/匹配/频率闸门 + 站内/邮件/Webhook 通知（HMAC 签名 + 重试）**、**通知中心与订阅管理页**、**实体/主题图谱页与实体详情**、**3 个政策信源（EU AI Act / NIST / 网信办）**、**MCP Server 5 个只读工具**、**部署与运维手册**；剩余：订阅驱动的知识定向更新、政策源解析校准、认证与 CI 实跑 |

**阶段 0 已验证（2026-12-14）**：
- **数据库**：`ai-radar-postgres-1`（`pgvector/pgvector:pg16`）healthy，数据持久化在 Docker 命名卷 `ai-radar_pgdata`，PostgreSQL 不设密码（trust，仅本地）；`schema.sql` 已执行并校验 27 表、扩展 `vector` + `pg_trgm`、5 个 `vector(1024)` 列、3 个 HNSW 索引、S1~S10 增补列齐全。
- **Alembic 基线**：`backend/alembic` 基线 `0001_baseline` 在全新测试库实测与 `schema.sql` 完全一致（27 表 / 62 索引 / 3 HNSW / 37 CHECK / 48 FK），`downgrade base → upgrade head` 循环通过；主库已 `stamp` 到 `0001_baseline`。
- **信源**：15 个一期信源健康检查 **14 ok / 1 degraded（机器之心，JS 壳页）/ 0 blocked / 0 broken**，种子写入 `sources` 表 15 条并全部启用；GitHub Releases 按 Q20 走 GitHub REST API（`GITHUB_TOKEN` 存于本地 `.env` 验证通过）；robots 通配符匹配与 GitHub API 检查共 10 个单测。
- **后端容器**：`ai-radar-api:latest` 镜像构建成功；postgres / redis / minio 均为 healthy；`minio-init` 创建私有桶 `ai-radar-snapshots`；api `/healthz` 返回 ok、`/readyz` 显示 database ok、redis ok；`worker-orchestration`、`worker-collect`（6 个队列）、`beat` 运行中。
- **前端脚手架**：`frontend/` 使用 Next.js 15 + React 19 + Ant Design 5 + ECharts + TanStack Query，首页含后端 `/healthz` 连通检查，10 个业务页面占位路由；`tsc --noEmit` 与 `npm run build` 通过（13 条路由）。
- **LLM / Embedding 冒烟测试**：`backend/scripts/smoke_llm.py` 支持 OpenAI 兼容 / Anthropic / DeepSeek / Ollama 及 TEI / OpenAI 兼容 / 本地 ONNX Embedding，7 个单测。**2026-12-14 实测 4/4 通过**：`small` / `medium` / `strong` 均为 DeepSeek `deepseek-flash`（`https://api.deepseek.com`，回复 `pong`，约 340~440ms）；Embedding 当时为本机 Ollama `bge-m3`（`openai_compatible` 协议，`dim=1024`）。**2026-12-16 起** Embedding 改为本地 ModelScope ONNX（`D:/models/bge-m3`，`local_onnx`），`smoke_llm.py --skip-llm` 实测 `dim=1024`、冷启动约 3.9s；api/worker 容器通过 compose 挂载 `/models/bge-m3`。
- **CI**：`.github/workflows/ci.yml` 含 backend（ruff + pytest）、frontend（typecheck + build）、compose config 三个 job，YAML 已校验。

**阶段 0 受环境限制未验证项**：
- **前端 Docker 镜像**：`deploy/Dockerfile.frontend` 与 compose `frontend` 服务（`--profile frontend`）已就绪，但本机拉取 `node:20-alpine` 超时未能构建验证；宿主 `npm run build` 已验证。
- **CI 实际运行**：当前目录不是 git 仓库且无远端，工作流未在 GitHub Actions 上执行过。
- **MinIO 镜像**：`minio/minio`、`minio/mc` 官方镜像拉取被拒（registry denied），compose 暂用本机已有的同名 MinIO 发行版镜像 `pgsty/minio:RELEASE.2026-06-18T00-00-00Z`（可用 `MINIO_IMAGE` 覆盖）。

**一期进展（2026-12-14，Runtime/Orchestrator + Collector）**：
- **Runtime**（`backend/app/runtime/`）：`AgentLoop`（模型 → 工具调用 → 观察，JSON 输出校验与一次纠正）、token 预算与最大步数硬限制、工具注册表与 Agent 白名单、只读工具自动重试 / 写工具不重试、LLM 可重试错误指数退避、上下文压缩（≥70% 预算时折叠旧工具结果并保持 tool_call 协议合法）、`agent_steps` 逐步骤审计与 `agent_runs` token 累计。
- **LLM 客户端**（`backend/app/core/llm.py`）：三档路由（small/medium/strong），支持 OpenAI 兼容协议（DeepSeek/OpenAI/Ollama 等）与 Anthropic Messages 协议，统一工具调用与用量解析。
- **Orchestrator**（`backend/app/agents/orchestrator.py`）：常见意图（collect/analyze/trend/report/qa/track/composite）走确定性 DAG 模板并按目标文本提取信源与「最多 N 条」；未命中模板时用强模型 Agent Loop + 只读工具（`get_sources`/`get_recent_stats`）生成计划，Pydantic 校验 + 防环。
- **LangGraph 编排**（`backend/app/graph/`）：`plan → execute（就绪节点可并行）→ human_review（interrupt）→ finalize`；PostgresSaver 持久化检查点（自动创建 4 张 `checkpoint*` 表），`agent_runs.checkpoint` 保存摘要；`waiting_review` 可由人工 approve/reject 恢复，`failed` 以新线程重跑。
- **Collector**（`backend/app/collectors/`、`app/pipeline/dedup.py`）：适配器 `rss`（feedparser + feed 自动发现）/ `html`（trafilatura 正文提取 + 链接启发式）/ `github_api`（Q20，Token 认证）/ `signals_only`（Hacker News 仅作热度信号）；robots.txt 强制校验（禁止即停用并标记）、域名级限速、明确 User-Agent；去重 L1 URL 哈希 / L2 内容哈希 / L3 SimHash（64 位，海明 ≤3，7 天窗口）；正文快照上传 MinIO（`s3://ai-radar-snapshots/raw/...`），默认只存摘要与元数据；连续失败达阈值自动停用并 Webhook 告警；NUL 控制字符清洗。
- **异步与调度**：Celery 队列任务 `execute_agent_run` / `resume_agent_run`（orchestration 队列）与 `collect_source` / `dispatch_due_sources`（collect 队列，每 5 分钟由 Beat 派发到期信源，Redis 锁防同源并发）。
- **运行追踪 API**：`POST/GET /api/v1/runs`、`GET /runs/{id}`、`GET /runs/{id}/steps`、`GET /runs/{id}/stream`（SSE）、`POST /runs/{id}/cancel`、`POST /runs/{id}/resume`。
- **实测**：
  - 通过 API 创建任务「抓取 simonwillison 最新资讯，最多 2 条」→ run 5 `succeeded`：步骤 1 orchestrator（模板规划）、步骤 2 collector（2 条新文档，2682ms），raw_documents 与 MinIO 快照（`raw/15/2026/12/*.txt`）落库，SSE 输出 step/status 事件。
  - 触发 `dispatch_due_sources`：14 个到期信源全部 `success`（arxiv×3、OpenAI、DeepMind、HF Blog、GitHub Releases、GitHub Trending、HF Daily Papers、Anthropic、机器之心、量子位、TechCrunch、Hacker News signals-only），累计 raw_documents **485** 条（18 条重复被标记、389 条有快照）。
- **测试（Collector 里程碑）**：99 个单元测试（运行时循环、LLM 协议、Orchestrator、适配器、SimHash、限速器、robots 等）+ 5 个 DB 集成测试（去重/失败停用/端到端 collect/composite 人工审核/resume，`RUN_DB_TESTS=1`）；Analyst 里程碑后为 110 单元 + 6 DB。

**一期进展（2026-12-15，Analyst 分析流水线）**：
- **数据层增强**（`backend/app/db/base.py`）：自定义 `Vector(1024)` 类型（写入 `list[float]` → `[..]` 字面量并 `CAST(:p AS vector)`，读取 pgvector 文本回 `list[float]`，不依赖 `pgvector-python`）；固定 `EMBEDDING_DIM=1024`。
- **Embedding 客户端**（`backend/app/core/embeddings.py`）：支持 `local_onnx`（ONNX Runtime CPU 直接加载本地模型目录，`sentence_embedding`/CLS + L2 归一）/ OpenAI 兼容 / Ollama（`POST /embeddings`）/ TEI（`POST /embed`），批量失败自动降级逐条，维度强校验；`app/core/http.py` 对 localhost / host.docker.internal 自动绕过系统代理（修复本机代理导致 502）。
- **文本工具**（`backend/app/pipeline/`）：`chunking.py` 按句末/换行滑窗分块（默认 800 字、重叠 100）；`tokenizer.py` 用 jieba 分词写入 `article_chunks.tsv`；`evidence.py` 逐字子串校验 `key_points[].evidence`，不通过即丢弃并记录原因。
- **Analyst Agent**（`backend/app/agents/analyst.py`、`app/prompts/analyst.py`，`prompt_version=analyst.v2`）：小模型粗筛 → 中模型分类/忠实摘要/要点/重要性/新颖度 → 证据校验 → 可信度与综合评分（`scoring_v1`，阈值 40/60/75）→ 分块 + Embedding → L4 余弦相似度去重（≥0.95 写 `articles.duplicate_of`）→ final_score ≥60 才做实体关系抽取 → 落库 `articles`/`article_chunks`/`entities`/`article_entities`/`entity_relations`；每次 LLM 调用严格 JSON 校验，失败重试 1 次并放宽输出预算、提示压缩结构（修复真实模型抽取 JSON 截断）；逐阶段写 `agent_steps`、累计 `agent_runs.tokens_used`。
- **接入**：`AgentRegistry` 注册真实 Analyst；Orchestrator 的 `analyze` 意图模板生成 `analyst.analyze_batch`（支持「最多 N 条」）；Celery `analyze` 队列任务 `analyze_pending`；worker 已订阅 analyze 队列。
- **真实模型实测（2026-12-15，run 29）**：DeepSeek `deepseek-flash` 三档 + 本机 Ollama `bge-m3`，分析 4 篇（arXiv cs.AI 论文、Anthropic 官方博客、TechCrunch AI ×2）全部 `analyzed`，34.5s / 11,348 tokens；其中 T1 博客得分 80.45，产出 4 个 chunk、12 个实体、8 条关系；两篇 T2 报道共 4 条编造证据被校验丢弃。检索验证：以论文标题为查询，关键词命中且向量最近邻排名第 1（相似度 0.8024，Embedding 68ms）；再以中文查询「多模态智能体长期记忆评测基准」检索英文论文，Top1 仍命中该论文（相似度 0.5852），验证中英文混合语义检索可用。复跑命令见「6. Analyst 流水线真实模型冒烟」。
- **测试**：新增 `test_analyst_utils.py`（分块/证据/分词/Embedding 协议与维度/代理绕过/JSON 重试放宽）与 `test_analyst_db.py`（真实 PG 全流水线：评分决策、证据丢弃、tsv 关键词、向量最近邻、L4 重复、实体关系、审计步骤）；单元测试 110 个、DB 集成测试 6 个全部通过。

**一期进展（2026-12-15，W4~W5：检索问答 / 日报 / Reviewer / 前端）**：
- **检索与问答**（`app/services/search.py`、`app/api/v1/search.py`）：关键词 `tsv`（jieba + tsquery OR + 停用词）与向量近邻双路召回，RRF（k=60）融合后按文章去重；向量不可用时自动降级关键词；`/search` 返回 RRF 分数与片段，`/qa` 用强模型基于证据回答并校验 `[n]` 引用，无证据明确拒答；支持 SSE 事件（整段 delta，非 token 级）。
- **报告与审核**（`app/agents/report.py`、`app/agents/reviewer.py`、`app/workers/tasks/report.py`）：日报/周报模板生成 Markdown，Top 要闻 + 分领域速览 + 待证实区块 + 引用列表，写 `reports`/`report_citations` 并进入 `reviewing`；Celery Beat 每日 07:30 生成日报；Reviewer 做引用编号连续/悬空/文章存在性、要点证据定位、`duplicate_of` 去重校验，结果写 `reviews` 并推进目标状态。
- **业务 API**（`app/api/v1/`）：`/articles`（筛选/分页/详情含要点/实体/事件/引用报告）、`/sources`（启停/间隔/手动采集/采集记录）、`/reports`（列表/详情/生成/发布）、`/reviews`（待审队列/人工结论）、`/search`、`/qa`；增加 CORS 配置。
- **前端**：资讯流、文章详情、检索问答、报告列表/详情、信源管理、运行追踪、人工审核台均接真实 API；`npm run typecheck` 与 `npm run build`（14 条路由：首页 + 9 个业务页面 + 动态详情 2 个 + `_not-found`）通过，并用浏览器验证资讯流/详情/检索/报告页面。
- **评估回归**（`scripts/eval_regression.py`）：从已分析文章生成五类 `eval_cases`，结果写 `eval_results`；2026-12-16 实测：qa Recall@5=100%（9 条）、summary 证据可定位率 100% + LLM 忠实度 91.9%（9 条）、classification accuracy 77.8%/macro-F1 0.698（9 条，`--judge`）、entity 落地率 92.7%/关系合法率 100%（6 条）、dedup 20 对负例全对（库中暂无正例，P/R 记 n/a）。
- **实测**：报告 run 61 生成 9 篇日报 / 9 条引用，Reviewer 两项检查 pass 并进入 `waiting_review`（run 74 复跑生成 report_id 7）；问答 run 60 真实 DeepSeek 返回 2 条引用；测试为 128 单元 + 7 DB 集成，全部通过。**2026-12-15 对齐核对**：曾发现 `reports` / `reviews` 表为空（历史行缺失，步骤记录仍在）；随后通过 `POST /api/v1/reports` 重新触发 **run 81** 复现——生成 report_id 8（daily，2026-12-15，`reviewing`，9 条引用），Reviewer `citation_check` / `dedup_check` 均 pass，TD-D19 已关闭。
- **2026-12-16 Embedding 切换**：使用 `D:/models/bge-m3`（ModelScope，ONNX）作为本地 Embedding，`EMBEDDING_PROVIDER=local_onnx`；`smoke_llm.py --skip-llm` 输出 `dim=1024`，中文查询与英文相关句余弦 0.656 / 无关句 0.316；已用 `scripts/reindex_embeddings.py --all` 重算 32 个 chunk（12.7s），中文查询「多模态智能体的长期记忆评测」检索 Top1 命中 Beyond Recall（0.5922）。

**二期进展（2026-12-16，Knowledge / Trend / 周报 / 前端 / 评估）**：
- **Knowledge Agent**（`app/agents/knowledge.py`、`app/prompts/knowledge.py`）：文章向量与活跃事件质心余弦 ≥0.85 且标题/实体重叠达阈值即归并，否则新建事件并写质心；canonical 优先一手来源；全 T3/T4 → `verification_status=unverified`（只写 `kind=summary` 并加「【待证实】」）；按 tag 建主题并写 `article_topics`；`final_score ≥ 75` 沉淀 `fact` 知识条目并强制 `knowledge_citations`（无引用不落库）；来源等级/时间判 supersede，歧义时 LLM 判矛盾 → disputed；`reconcile` 标记到期 outdated；实体按归一化名合并并迁移关联。
- **Trend Agent**（`app/agents/trend.py`、`app/services/trends.py`、`app/collectors/external.py`、`app/prompts/trend.py`）：GitHub stars/forks 与 HN 点数/评论采集（24h 去重）；`heat_v1` 每日主题/实体指标幂等 upsert（回溯 14 天、7 日增长率）；emerging / surging / declining / co_occurrence 检测；强模型基于指标与证据文章生成解读，校验 `[article_id]` 引用，不合格回退模板。
- **周报与审核**：周报新增「趋势信号」「知识沉淀」章节，`[article_id]` 改写为报告引用号 `[n]`；Reviewer 新增 `review_report_facts`（逐句核查引用证据，LLM 不可用时降级不阻断）。
- **API 与前端**：`/knowledge`、`/entities`、`/entities/{id}/relations`、`/topics`、`/graph`、`/trends/overview`、`/trends/signals`、`/trends/metrics/{topics,entities}`；前端 `/trends`（概览 + ECharts 热度曲线 + 信号表）与 `/knowledge`（筛选 + 详情抽屉 + 引用）。
- **调度**：知识入库每 30 分钟；指标 00:30、信号检测 01:00、外部信号 01:30、知识过期检查 03:00；周趋势周一 07:00、周报周一 07:30。
- **实测**（真实库 9 篇）：9 事件（7 corroborated / 2 unverified）、42 主题、45 `article_topics`、1 条 fact 知识条目 + 1 条引用、43 主题日 + 47 实体日指标；单日数据未达 emerging 阈值（信号 0，符合预期）；集成测试用 3 事件样本验证信号与 evidence；真实强模型解读含 `[14][16][21]`。

**三期进展（2026-12-16，订阅通知 / 图谱 / 政策信源 / MCP / 部署手册）**：
- **订阅与通知**（`app/services/subscriptions.py`、`app/workers/tasks/subscriptions.py`、`app/api/v1/subscriptions.py`）：四类订阅目标（topic/entity/keyword/source）+ `min_score` 过滤 + `realtime`/24h/7d 频率闸门 + `(subscription_id, article_id)` 去重；站内通知直接落 `notifications`，Webhook 带 `X-AI-Radar-Signature: sha256=<hmac_sha256(secret, body)>`，失败按 `NOTIFICATION_MAX_ATTEMPTS` 重试并记录 `attempt_count`/`error`，邮件走 SMTP（未配置时记 failed 不阻断站内）；Beat 新增 `match-subscriptions`（10 分钟）与 `deliver-notifications`（2 分钟）。
- **API 与前端**：`/api/v1/subscriptions`（GET/POST/PATCH/DELETE + `run` 立即匹配投递）、`/api/v1/notifications`（列表 + 批量已读）；前端 `/subscriptions`（表格 + 新建 Modal + 启停/删除）、`/notifications`（未读筛选 + 批量已读 + 原文链接）。
- **图谱**：`/api/v1/graph`（实体/主题，深度 1~2）、`/entities/{id}`（详情 + 关系 + 文章）、`/entities/{id}/relations`；前端 `/graph`（ECharts force 布局，可切换实体/主题与跳数）与 `/entities/[id]`。
- **政策信源**：`seed_sources.py` 新增 `POLICY_SOURCES`（EU AI Act、NIST AI、国家网信办）与 `--include-policy`；`source_healthcheck.py --include-policy` 复核；实测 3/3 ok，DB 启用源增至 18 个，两个 HTML 源直采各 2 条成功（NIST 另有 goal 驱动采集记录）。
- **MCP Server**（`app/mcp/server.py`、`scripts/run_mcp_server.py`）：只读工具 `search_articles` / `get_article` / `search_knowledge` / `get_trend_overview` / `list_sources`（mcp 2.x `MCPServer`），支持 `stdio`/`sse`/`streamable-http`；`--selftest` 5/5 通过（向量检索命中 article 28、趋势日期 2026-12-15、信源 18）。
- **部署与运维**：新增 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)（环境要求、`.env` 分组、首次部署、调度表、监控告警、备份恢复、故障排查、升级、MCP 接入）。
- **测试**：`pytest` **181 passed**（168 单元 + 13 DB，新增订阅工具 4 例与 MCP 1 例）；`ruff` 通过；前端 `typecheck` + `build` 通过。

**已知限制（三期后续）**：
- 订阅命中尚未触发定向 `knowledge.reconcile`（重大变化由 Knowledge 常规轮次判定，TD-D24）；`notifications` 无 payload 字段，内容读取时拼装。
- 订阅未做用户级鉴权与静音时段；Webhook 地址/密钥为全局配置（`WEBHOOK_URL`/`WEBHOOK_SIGNING_SECRET`），订阅级自定义 URL 未支持。
- 政策信源使用通用 HTML 启发式，标题粒度、正文提取、编码与分页未逐源校准（TD-D25）；更多信源仍按批接入（TD-14 余项）。
- MCP 仅提供只读工具，鉴权与限流未实现（建议内网 stdio 使用）；外部客户端配置见 `docs/DEPLOYMENT.md`。

**已知限制（二期后续）**：
- 主题由文章 tag 派生（`origin=discovered`），BERTopic 候选簇发现与事件归并阈值尚未用真实转载样本校准（TD-D21）；外部信号仅 GitHub/HN（TD-D22）。
- 知识冲突判定仅在「同实体 + 同主题 + 同标题」命中时触发，表述差异大的冲突可能漏判（TD-D23）。
- 周报为模板 + 趋势/知识章节，专题报告与 LLM 编辑视角未实现；评估集样本规模受现有文章限制、标注为产出基线。
- HTML 采集为通用启发式（如 GitHub Trending 会混入部分非仓库链接），后续可为站点配置选择器；Playwright 适配器未实现；HTML 源作者/发布时间常缺失。
- L4 去重当前以每篇首个 chunk 的最近邻比较（阈值 0.95）；跨语言/改写转载的召回需用样本校准。
- 认证（JWT/RBAC）、Langfuse 埋点（NFR-OBS-03）尚未接入；`/qa` 的 SSE 为整段 delta，不是逐 token 流式。
- 本机 Embedding 已切换为 `D:/models/bge-m3`（ONNX，1024 维）；更换模型/路径后需执行 `scripts/reindex_embeddings.py` 重算向量，否则新旧向量空间不一致会导致召回下降。

完整的需求完成度与实现映射见 [需求追踪矩阵](docs/REQUIREMENT_TRACEABILITY_MATRIX.md)；开发进度见 [docs/PROGRESS.md](docs/PROGRESS.md)，遗留问题见 [docs/TECHNICAL-DEBT.md](docs/TECHNICAL-DEBT.md)。

## 文档导航

| 文档 | 说明 |
|---|---|
| [CLAUDE.md](CLAUDE.md) | 项目上游依据：背景、核心功能、技术栈、项目约束、架构、数据模型、信源策略、关键设计决策、MVP 路线、前端页面、评估与质量 |
| [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) | 开发计划基线：架构与模块、目录结构、数据层、各 Agent 设计（schema/工具/终止条件/提示词要点）、评分与热度公式、API 清单、Celery 调度、认证、前端、评估、测试、部署 |
| [docs/PROGRESS.md](docs/PROGRESS.md) | 开发进度：阶段状态、里程碑完成情况、实测记录、测试门禁与下一步 |
| [docs/TECHNICAL-DEBT.md](docs/TECHNICAL-DEBT.md) | 技术债：未实现功能、已知缺陷、风险跟踪与按优先级的补全计划 |
| [docs/IMPLEMENTATION-PLAN.md](docs/IMPLEMENTATION-PLAN.md) | 实施计划：里程碑与排期、风险与应对、待人工审核确认事项清单（Q1~Q20）、各期期终评审（§1.6~§1.8） |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | 部署与运维手册：环境要求、配置分组、首次部署、调度表、监控告警、备份恢复、故障排查、升级与 MCP 接入 |
| [docs/REQUIREMENT_TRACEABILITY_MATRIX.md](docs/REQUIREMENT_TRACEABILITY_MATRIX.md) | 需求追踪矩阵（RTM）：需求 ID → 设计条款 → 代码/测试产物 → 状态，随开发进度增量更新 |
| [docs/review-decisions.md](docs/review-decisions.md) | 人工评审决议：Q1~Q18 按建议默认值；Q19（Langfuse 轨迹埋点清单）全部采纳；Q20（GitHub Releases 改用 GitHub API）已确认 |
| [docs/langfuse-trace-points.md](docs/langfuse-trace-points.md) | Langfuse 轨迹埋点规范（T-01~T-24，已审核并并入开发计划 §6.9，含审核结论） |
| [schema.sql](schema.sql) | PostgreSQL 建表脚本（27 张表，含评审增补 S1~S10） |
| [sources.md](sources.md) | 信源清单与分级（T1~T4、一期 15 个信源、抓取合规约定） |
| [docs/source-health-report.json](docs/source-health-report.json) | 2026-12-14 全量 15 个一期信源健康检查报告（逐源状态、robots、条目数、元数据覆盖率、发现的 feed 地址）；政策源见 `docs/source-health-report-policy.json`（2026-12-16，3/3 ok） |

## 架构概览

**Research Orchestrator + 多个专业 Worker + 共享知识数据层**：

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

数据处理流水线：`raw_documents`（去重）→ `articles`（摘要、分类、评分）→ `article_chunks`（向量化）→ `events`（聚类）→ `entities` / `topics` → `knowledge_items` → 每日指标与趋势信号 → `reports`。

技术栈：Python + FastAPI、LangGraph、自定义 Agent Loop、PostgreSQL + pgvector（1024 维，bge-m3）、feedparser / trafilatura / Playwright、pandas + BERTopic / HDBSCAN、Celery + Redis + Celery Beat、Next.js、Langfuse、S3 兼容存储、MCP。

## 目录结构

```text
.
├── CLAUDE.md                  # 上游依据
├── DEVELOPMENT_PLAN.md        # 开发计划基线（设计/接口/任务）
├── README.md                  # 本文件
├── schema.sql                 # 数据库结构（27 表）
├── sources.md                 # 信源清单与分级
├── .env.example               # 环境变量模板（复制为 .env）
├── .gitignore / .dockerignore
├── .github/workflows/ci.yml   # CI：backend lint+pytest / frontend typecheck+build / compose config
├── docs/
│   ├── IMPLEMENTATION-PLAN.md # 里程碑/排期、风险、待审核清单
│   ├── PROGRESS.md            # 开发进度与实测
│   ├── TECHNICAL-DEBT.md      # 技术债与后续补全计划
│   ├── review-decisions.md    # 评审决议（Q1~Q20）
│   ├── langfuse-trace-points.md  # 轨迹埋点规范 T-01~T-24（已审核）
│   ├── source-health-report.json # 15 个一期信源健康检查报告（2026-12-14）
│   ├── source-health-report-policy.json # 3 个政策信源健康检查报告（2026-12-16）
│   ├── DEPLOYMENT.md          # 部署与运维手册
│   └── REQUIREMENT_TRACEABILITY_MATRIX.md  # 需求追踪矩阵
├── backend/
│   ├── pyproject.toml         # 依赖与工具配置（extras: collector/agent/trend/storage/embedding/mcp/dev）
│   ├── alembic.ini / alembic/ # 迁移基线：versions/0001_baseline.py（执行 schema.sql）
│   ├── app/
│   │   ├── main.py            # FastAPI 入口（/healthz、/readyz、/api/v1/*）
│   │   ├── core/              # config.py、llm.py、embeddings.py、http.py（本地地址绕代理）、storage.py、observability.py
│   │   ├── api/v1/            # runs/articles/sources/reports/reviews/search/subscriptions/notifications/graph/entities/topics/trends/knowledge + router
│   │   ├── db/                # base.py（Vector 类型）、models.py（27 表）、session.py
│   │   ├── runtime/           # loop.py（Agent Loop/重试/压缩）、tools.py（工具与白名单）、recorder.py、context.py、errors.py
│   │   ├── agents/            # orchestrator/collector/analyst/knowledge/trend/report/reviewer + registry
│   │   ├── graph/             # state.py、builder.py（plan/execute/review/finalize）、checkpointer.py（Postgres/内存）
│   │   ├── collectors/        # robots.py、ratelimit.py、adapters.py（rss/html/github_api）、service.py、external.py（GitHub/HN 信号）
│   │   ├── mcp/               # server.py（MCP Server，5 个只读工具）
│   │   ├── pipeline/          # url.py、dedup.py、chunking.py、tokenizer.py、evidence.py
│   │   ├── prompts/           # analyst.py、knowledge.py、trend.py、report.py
│   │   ├── services/          # scoring.py、heat.py、search.py（RRF/问答）、trends.py、subscriptions.py、evaluation.py、runs.py、alerts.py
│   │   └── workers/           # celery_app.py（队列/路由/Beat）、tasks/{orchestration,collect,analyze,knowledge,trend,report,subscriptions}.py
│   ├── scripts/
│   │   ├── init_db.py         # 对空库执行 schema.sql
│   │   ├── seed_sources.py    # 写入一期 15 个信源（`--include-policy` 追加 3 个政策源）
│   │   ├── source_healthcheck.py  # 信源健康检查（robots/RSS/HTML/API/GitHub API；`--include-policy`）
│   │   ├── smoke_llm.py       # LLM 三档 + Embedding 连通性冒烟测试
│   │   ├── smoke_analyst.py   # Analyst 真实模型冒烟：分析 3~5 篇并验证检索
│   │   ├── eval_regression.py # 评估集 v1：qa/summary/classification/entity_extraction/dedup 五类回归
│   │   ├── reindex_embeddings.py # 换 Embedding 模型/路径后重建 chunk 向量
│   │   └── run_mcp_server.py  # MCP Server 启动（stdio/sse/streamable-http）与 --selftest
│   └── tests/                 # unit/（22 文件 168 用例）、integration/（13 个 DB 集成用例）、fakes.py、conftest.py
├── frontend/                  # Next.js 15 + React 19 + Ant Design 5 + ECharts + TanStack Query
│   ├── package.json / tsconfig.json / next.config.ts
│   └── src/
│       ├── app/               # 首页 + 资讯流/详情/检索问答/报告/信源/运行/审核 + 趋势/知识库/图谱/实体详情/订阅/通知
│       ├── components/        # AppShell（侧边导航）、Providers（TanStack Query）、PagePlaceholder
│       └── lib/               # api.ts（API 客户端与类型）、nav.ts（页面与分期清单）
└── deploy/
    ├── docker-compose.yml     # postgres(pgvector)/redis/minio/minio-init/api/worker/beat/frontend(profile)
    ├── Dockerfile.backend     # api / worker / beat / minio 共用镜像
    └── Dockerfile.frontend    # 前端镜像（node:20-alpine 多阶段构建）
```

计划中约定、尚未创建的内容：`backend/tests/fixtures/sources`（每信源验收样本）、评估集其他任务类型（见 `DEVELOPMENT_PLAN.md` §3、§12）。

## 快速开始

### 前置条件

- Python 3.12+ 与 [uv](https://docs.astral.sh/uv/)
- Docker Desktop（用于 PostgreSQL/pgvector、Redis、MinIO）
- Node.js 20+（前端脚手架已建立，本地开发/构建需要）

### 1. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env：填入 LLM_SMALL/MEDIUM/STRONG_*、EMBEDDING_*、JWT_SECRET 等；密钥不要提交到仓库
# 数据库已按约定不设密码：DATABASE_URL=postgresql+psycopg://airadar@postgres:5432/airadar
```

### 2. 启动基础设施与后端（Docker Compose）

数据库数据存放在 Docker 命名卷中（`ai-radar_pgdata`、`ai-radar_miniodata`），容器重建或 `docker compose down` 不会丢数据；只有 `down -v` 才会删除卷。

```bash
# 首次：启动 PostgreSQL（pgvector/pg16，无密码 trust 认证；数据写入命名卷 ai-radar_pgdata）
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres

# 首次初始化数据库（二选一；仅用于空库）
#   A. 直接执行 schema.sql（当前主库即用此方式初始化）
cd backend
.venv/Scripts/python.exe scripts/init_db.py --database-url "postgresql://airadar@localhost:5432/airadar"
cd ..
#   B. 用 Alembic 基线（等价于 schema.sql，并写入 alembic_version）
#   cd backend && DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m alembic -c alembic.ini upgrade head && cd ..

# 启动全部后端容器（Redis、MinIO 及建桶、API、Worker、Beat）
docker compose --env-file .env -f deploy/docker-compose.yml up -d redis minio minio-init api worker-orchestration worker-collect beat
```

- API 文档：<http://localhost:8000/docs>；健康检查：<http://localhost:8000/healthz>、<http://localhost:8000/readyz>（应显示 database ok、redis ok）。
- MinIO 控制台：<http://localhost:9001>；桶 `ai-radar-snapshots` 由 `minio-init` 自动创建并设为私有。
- 查看容器状态：`docker compose --env-file .env -f deploy/docker-compose.yml ps`。

### 3. 本机开发（不使用容器跑 API）

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]" feedparser   # Linux/macOS 将路径换成 .venv/bin/python
# 注意：本机运行时把 .env 中的主机名改为 localhost，例如：
#   DATABASE_URL=postgresql+psycopg://airadar@localhost:5432/airadar（无密码）
#   REDIS_URL=redis://localhost:6379/0
#   S3_ENDPOINT_URL=http://localhost:9000

# 单元测试与代码检查
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m ruff check app scripts tests

# 运行 API
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

### 4. 信源验证与种子数据

```bash
cd backend
# 健康检查（输出报告到 docs/source-health-report.json）
.venv/Scripts/python.exe scripts/source_healthcheck.py
.venv/Scripts/python.exe scripts/source_healthcheck.py --only arxiv_cs_ai,hacker_news

# 预览 / 写入 15 个一期信源（新写入默认 enabled=false；按健康检查报告启用 ok/degraded 的信源）
.venv/Scripts/python.exe scripts/seed_sources.py --dry-run
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe scripts/seed_sources.py --enable-from-report ../docs/source-health-report.json
```

### 5. LLM / Embedding 连通性冒烟测试

在 `.env` 中配置模型与密钥后（三档可只配其中几档）：

```text
# OpenAI 兼容（openai / deepseek / ollama / openai_compatible 等）
LLM_SMALL_PROVIDER=deepseek
LLM_SMALL_MODEL=<模型名>
LLM_SMALL_API_KEY=<密钥>
LLM_SMALL_BASE_URL=http://...  # 可空：openai→api.openai.com/v1，deepseek→api.deepseek.com/v1，ollama→localhost:11434/v1
# Anthropic 原生协议
LLM_STRONG_PROVIDER=anthropic
LLM_STRONG_MODEL=<模型名>
LLM_STRONG_API_KEY=<密钥>
# Embedding（Q3：bge-m3，1024 维）—— 当前使用本地 ONNX 模型目录（ModelScope 下载）：
EMBEDDING_PROVIDER=local_onnx
EMBEDDING_MODEL=bge-m3
EMBEDDING_DIM=1024
EMBEDDING_MODEL_PATH=D:/models/bge-m3   # 模型目录（含 onnx/model.onnx + onnx/model.onnx_data + tokenizer.json）
EMBEDDING_MAX_LENGTH=8192
EMBEDDING_ONNX_THREADS=0                # 0 = 交给 ONNX Runtime 决定
# 也可改回 HTTP 服务：EMBEDDING_PROVIDER=openai_compatible / ollama / tei + EMBEDDING_BASE_URL
```

**当前本机 LLM / Embedding 配置（2026-12-16，密钥与模型路径在本地 `.env`，不入库）**：

| 项 | 配置 | 实测 |
|---|---|---|
| `LLM_SMALL` / `LLM_MEDIUM` / `LLM_STRONG` | provider=`OpenAI`，base_url=`https://api.deepseek.com`，model=`deepseek-flash`，三档均已配置 API Key | ✅ 三档均回复 `pong` |
| Embedding | `D:/models/bge-m3`（ModelScope 下载的 ONNX 版：`XLMRobertaModel`、hidden 1024、CLS pooling、max_seq_length 8192），`provider=local_onnx`，`model=bge-m3` | ✅ `dim=1024`；冷启动约 3.9s（首次加载 2.26GB 权重） |
| 容器内访问 Embedding | compose 对 api/worker-orchestration/worker-collect 只读挂载 `${EMBEDDING_MODEL_DIR_HOST:-D:/models/bge-m3}:/models/bge-m3`，容器内 `EMBEDDING_MODEL_PATH=/models/bge-m3` | ✅ 2026-12-16 重建镜像后容器内 `smoke_llm.py --skip-llm` `dim=1024`（冷启动约 18s），`/readyz` 与中文向量检索正常 |

> Embedding 补充说明：
> - 本地推理依赖 `onnxruntime` + `tokenizers`（`pyproject.toml` 的 `embedding` extra；本地 venv 已安装），优先读取 ONNX 输出 `sentence_embedding`，缺失时退回 CLS pooling，最后统一做 L2 归一化。
> - 本地 ONNX 不依赖 Ollama/TEI 等外部服务；若改用 TEI 自托管服务（`provider=tei`，`POST {EMBEDDING_BASE_URL}/embed`）或其他 OpenAI 兼容服务，改对应 `EMBEDDING_*` 即可，维度必须保持 1024（否则需同步改 `vector(1024)` 字段并重建索引）。
> - **更换模型或模型路径后必须重建向量**：`backend/scripts/reindex_embeddings.py`（默认只补 `embedding IS NULL` 或 `embedding_model` 不一致的 chunk，`--all` 全量；支持 `--limit`/`--batch-size`/`--dry-run`）。

```bash
cd backend
.venv/Scripts/python.exe scripts/smoke_llm.py               # 测三档 + Embedding（当前应 4 ok / 0 fail）
.venv/Scripts/python.exe scripts/smoke_llm.py --tier strong
.venv/Scripts/python.exe scripts/smoke_llm.py --skip-llm    # 只测 Embedding
.venv/Scripts/python.exe scripts/smoke_llm.py --skip-embedding
```

退出码 0 表示所有已配置项通过（未配置项显示 SKIPPED）；1 表示有失败项。脚本不会打印密钥。

### 6. Analyst 流水线真实模型冒烟（可选）

前置：PostgreSQL/MinIO 已启动，`raw_documents` 中存在尚未分析（无 `articles` 记录）且含正文快照的文档；`.env` 已配置 LLM 与 Embedding。宿主机运行时 `.env` 里的 `postgres`/`minio` 主机名不可用，用参数覆盖为 localhost：

```bash
cd backend
.venv/Scripts/python.exe scripts/smoke_analyst.py --limit 3 \
  --database-url "postgresql+psycopg://airadar@localhost:5432/airadar" \
  --s3-endpoint http://localhost:9000

# 指定文档（跨信源）与检索查询
.venv/Scripts/python.exe scripts/smoke_analyst.py --ids 165,639,560,567 --query "agent memory benchmark" \
  --database-url "postgresql+psycopg://airadar@localhost:5432/airadar" --s3-endpoint http://localhost:9000

# 容器内运行（compose 已注入 DB/MinIO/Embedding 地址）
docker compose -f deploy/docker-compose.yml exec api python scripts/smoke_analyst.py --limit 3
```

脚本会真实调用 LLM 与 Embedding（产生费用），逐篇输出 `status/category/final_score/chunks/entities/relations/证据丢弃数`，随后以首篇入库文章标题做检索验证（关键词 `tsv` + 向量最近邻 Top5），并输出总 tokens。退出码 0 表示至少 1 篇 `analyzed` 且两种检索均命中。

### 7. 评估集 v1 与回归

覆盖五类任务（`--task qa|summary|classification|entity_extraction|dedup|all`）：

```bash
cd backend
# 从已分析文章生成五类用例（qa/summary/classification/entity_extraction/dedup）
.venv/Scripts/python.exe scripts/eval_regression.py --seed --task all --limit 20 \
  --database-url "postgresql+psycopg://airadar@localhost:5432/airadar"
# 规则 + 向量指标（不调用 LLM）
.venv/Scripts/python.exe scripts/eval_regression.py --task all --top-k 5
# 追加真实 LLM 判定：summary 忠实度 + classification 重跑比对
.venv/Scripts/python.exe scripts/eval_regression.py --task summary --judge
.venv/Scripts/python.exe scripts/eval_regression.py --task classification --judge
```

| 任务 | 指标 | 说明 |
|---|---|---|
| `qa` | Recall@K | 文章标题作查询，期望命中原文 |
| `summary` | 证据可定位率、忠实度（`--judge`） | 复用逐字子串校验；判定为 LLM 支持率 |
| `classification` | accuracy、macro-F1（需 `--judge`） | 与用例标注比对，标注当前为现有产出基线 |
| `entity_extraction` | 实体落地率、关系两端合法率 | 实体名是否可在原文定位 |
| `dedup` | precision / recall / accuracy | 用已存 chunk 向量与 `L4_DUPLICATE_THRESHOLD` 判定 |

Embedding 不可用时自动降级为关键词检索，`model_version` 记为 `keyword_only`；结果写入 `eval_cases`/`eval_results`，可用于换模型或提示词后的对比回归。

### 8. 数据库迁移（Alembic）

```bash
cd backend
# 当前主库已执行过 schema.sql，标记为基线（只写 alembic_version，不改表结构）
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m alembic -c alembic.ini stamp head
# 查看当前版本 / 历史
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m alembic -c alembic.ini current
# 全新空库：直接升到最新（基线 0001_baseline 逐条执行 schema.sql）
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m alembic -c alembic.ini upgrade head
# 后续结构变更：在 backend/alembic/versions/ 新增版本文件，不要修改 0001_baseline
```

> 注意：`alembic/env.py` 优先读取环境变量 `DATABASE_URL`，未设置时回退到应用配置（`.env` 中为容器主机名 `postgres`，在本机执行命令时请如上显式传入 `localhost` 连接串）。

### 9. 前端开发与构建

```bash
cd frontend
npm install            # 或 npm ci
npm run typecheck      # tsc --noEmit
npm run dev            # http://localhost:3000（首页会调用 NEXT_PUBLIC_API_BASE_URL/healthz）
npm run build          # 生产构建（验证：14 条以上路由，含 /subscriptions、/notifications、/graph、/entities/[id]）
npm start
```

- 环境变量：`NEXT_PUBLIC_API_BASE_URL`（默认 `http://localhost:8000`），构建期注入。
- 页面：首页（后端连通检查）+ 资讯流 `/articles`、文章详情 `/articles/[id]`、检索问答 `/qa`、报告 `/reports`、信源 `/sources`、运行追踪 `/runs`、趋势 `/trends`、知识库 `/knowledge`、图谱 `/graph`、实体详情 `/entities/[id]`、订阅管理 `/subscriptions`、通知中心 `/notifications`、审核台 `/reviews`。
- 前端容器：compose 中的 `frontend` 服务在 `frontend` profile 下，可用 `docker compose --env-file .env -f deploy/docker-compose.yml --profile frontend up -d --build frontend` 启动（本机因拉取 `node:20-alpine` 超时未实测构建）。

### 10. 运行任务（Orchestrator → Collector / Analyst / Report）

任务通过 API 创建并进入 Celery `orchestration` 队列，由 `worker-orchestration` 执行 LangGraph（计划 → 执行 → 人工审核中断 → finalize），每个步骤写入 `agent_steps`：

```bash
# 创建任务（目标中可写 "最多 N 条" 与信源 seed_key 来限定采集范围）
curl -s -X POST http://localhost:8000/api/v1/runs \
  -H "Content-Type: application/json" \
  -d '{"goal":"抓取 simonwillison 最新资讯，最多 2 条"}'
# → 201 {"id": 1, "status": "queued", "enqueued": true, ...}

curl -s http://localhost:8000/api/v1/runs/1                 # 状态 / 计划 / token / checkpoint
curl -s http://localhost:8000/api/v1/runs/1/steps           # 每步 agent_name / tool_name / 输入输出 / 耗时
curl -N http://localhost:8000/api/v1/runs/1/stream          # SSE：step / status 事件
curl -s -X POST http://localhost:8000/api/v1/runs/1/resume \
  -H "Content-Type: application/json" -d '{"decision":"approve"}'   # waiting_review / failed 时恢复
curl -s -X POST http://localhost:8000/api/v1/runs/1/cancel
```

- 分析任务：目标包含「分析 / 摘要 / 抽取」时 Orchestrator 生成 `analyst.analyze_batch` 计划（可用「最多 3 条」限定批量），Celery 投递到 `analyze` 队列；也可定时触发 `analyze_pending`。
- 定时采集：Celery Beat 每 5 分钟执行 `dispatch_due_sources`，对 `enabled=true` 且到达 `fetch_interval_minutes` 的信源投递 `collect_source`（Redis 锁 `lock:collect:{source_id}` 防止同源并发）。
- 复合任务（如「抓取…分析趋势…生成周报」）的计划为 collect → analyze → knowledge → trend → report → reviewer，并设置 `requires_human_review=true`；Collector/Analyst/Knowledge/Trend/Report/Reviewer 均已实现。
- 本地直接用真实数据库跑集成测试：

```bash
cd backend
RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m pytest -q tests/integration
```

### 11. 订阅与通知

```bash
# 新建订阅（target_type: topic|entity|source 需给对应 id；keyword 用 keyword_query）
curl -s -X POST http://localhost:8000/api/v1/subscriptions \
  -H "Content-Type: application/json" \
  -d '{"target_type":"keyword","keyword_query":"agent memory","min_score":60,"channel":"in_app","frequency":"realtime","active":true}'

curl -s http://localhost:8000/api/v1/subscriptions            # 列表
curl -s -X PATCH http://localhost:8000/api/v1/subscriptions/1 -H "Content-Type: application/json" -d '{"active":false}'
curl -s -X DELETE http://localhost:8000/api/v1/subscriptions/1
curl -s -X POST http://localhost:8000/api/v1/subscriptions/run   # 立即匹配 + 投递待发通知

curl -s http://localhost:8000/api/v1/notifications?unread_only=true
curl -s -X POST http://localhost:8000/api/v1/notifications/read -H "Content-Type: application/json" -d '{"ids":[1,2]}'
```

- 频率闸门：`realtime` 每轮参与；`daily` 该订阅 24 小时内已有通知则跳过；`weekly` 7 天内跳过；`(subscription_id, article_id)` 唯一避免重复推送。
- 投递：站内直接 `sent`；Webhook 使用 `WEBHOOK_URL` + HMAC 签名，失败按 `NOTIFICATION_MAX_ATTEMPTS` 重试；邮件需配置 `SMTP_*`。
- 定时：Beat `match-subscriptions`（10 分钟）与 `deliver-notifications`（2 分钟）。

### 12. MCP Server（外部 Agent 调用）

```bash
cd backend
# 自检：直调 5 个只读工具（不启动服务）
.venv/Scripts/python.exe scripts/run_mcp_server.py --selftest
# 启动（默认 stdio，供 Claude Desktop / 其他 MCP 客户端拉起）
.venv/Scripts/python.exe scripts/run_mcp_server.py --transport stdio
# HTTP 方式（按需；地址与端口由 MCP Server 默认设置决定）
.venv/Scripts/python.exe scripts/run_mcp_server.py --transport streamable-http
```

工具：`search_articles`、`get_article`、`search_knowledge`、`get_trend_overview`、`list_sources`（均只读）。客户端配置示例与注意事项见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

## 数据库与数据持久化（Docker，无密码）

按约定，本地/单机开发环境的数据全部存放在 Docker 中，PostgreSQL **不设置密码**：

| 项 | 取值 |
|---|---|
| 容器 | `ai-radar-postgres-1`（镜像 `pgvector/pgvector:pg16`，端口仅绑定 `127.0.0.1:5432`） |
| 认证 | `POSTGRES_HOST_AUTH_METHOD=trust`（免密码）；`POSTGRES_USER=airadar`、`POSTGRES_DB=airadar` |
| 容器内连接串 | `postgresql+psycopg://airadar@postgres:5432/airadar`（compose 内 api/worker/beat 自动注入） |
| 本机连接串 | `postgresql+psycopg://airadar@localhost:5432/airadar`（或 `psql -h localhost -U airadar -d airadar`） |
| 数据持久化 | Docker 命名卷 `ai-radar_pgdata` → 容器内 `/var/lib/postgresql/data`（`docker volume ls` 可见） |
| 数据清空 | `docker compose --env-file .env -f deploy/docker-compose.yml down -v`（删除卷，谨慎） |

> 安全边界：trust 认证允许本机任意用户免密连接 `127.0.0.1:5432`，**仅适用于本地/单机开发**；对外部署前必须改为密码认证（`POSTGRES_PASSWORD` + `scram-sha-256`）并在连接串中补回密码。

**已写入 PG 的数据（2026-12-14 实测）**：

| 项 | 结果 |
|---|---|
| 建表脚本 | `backend/scripts/init_db.py` 执行 `schema.sql` 成功；Alembic 基线 `0001_baseline` 已 `stamp`（`alembic_version = 0001_baseline`） |
| 表数量 | 27 张业务表 + `alembic_version` + 4 张 LangGraph 检查点表（`checkpoints`、`checkpoint_blobs`、`checkpoint_writes`、`checkpoint_migrations`，由 `PostgresSaver.setup()` 幂等创建，共 32 张） |
| 已采集数据（首次真实采集） | `raw_documents` 485 条（其中 18 条重复被标记 `raw_meta.dedup`）、快照 389 个（MinIO `ai-radar-snapshots/raw/...`）、`crawl_runs` 15 条（含 simonwillison 定向采集 1 条）、`agent_runs` 1 条 succeeded、`agent_steps` 2 条 |
| 扩展 | `vector`、`pg_trgm` |
| 向量列 / 向量索引 | 5 个 `vector(1024)` 列 / 3 个 HNSW 索引 |
| 评审增补列 | S1~S10 抽查存在（`events.verification_status`、`agent_runs.max_steps`、`subscriptions.source_id`、`users.password_hash` 等） |
| 信源种子 | `sources` 表 15 条（`seed_sources.py --update-existing --enable-from-report`）：**15 个全部启用**（GitHub Releases 为 `fetch_method=github_api`，已用 `GITHUB_TOKEN` 验证通过并启用） |
| 业务数据（2026-12-15 对齐核对 + 重新生成日报后） | `raw_documents` 591 条（Beat 持续采集增长）；`articles` 9 条（全部 `analyzed`）、`article_chunks` 32 块（1024 维向量 + jieba `tsv`）、`entities` 45 / `article_entities` 47 / `entity_relations` 26；`reports` 1（id 8，daily 2026-12-15，`reviewing`）/ `report_citations` 9 / `reviews` 2（citation_check、dedup_check 均 pass）；`eval_cases` 9 / `eval_results` 9（keyword_only，Recall@5=1.0）；`agent_runs` 9 条（succeeded 6 / waiting_review 3，最大 id 81） |

常用操作：

```bash
# 进入 psql
docker compose --env-file .env -f deploy/docker-compose.yml exec postgres psql -U airadar -d airadar
# 查看表清单与信源
docker compose --env-file .env -f deploy/docker-compose.yml exec postgres psql -U airadar -d airadar -c "\dt"
docker compose --env-file .env -f deploy/docker-compose.yml exec postgres psql -U airadar -d airadar -c "select config->>'seed_key' as seed_key, name, enabled from sources order by id;"
```

**运行中的容器（2026-12-14 实测）**：

| 容器 | 状态 | 说明 |
|---|---|---|
| `ai-radar-postgres-1` | healthy | `pgvector/pgvector:pg16`，数据卷 `ai-radar_pgdata`，无密码 trust |
| `ai-radar-redis-1` | healthy | `redis:7-alpine`，Celery broker/result、缓存与锁 |
| `ai-radar-minio-1` | healthy | `pgsty/minio:RELEASE.2026-06-18T00-00-00Z`（官方 `minio/minio` 拉取被拒的替代），数据卷 `ai-radar_miniodata` |
| `ai-radar-minio-init-1` | Exited (0) | 一次性创建私有桶 `ai-radar-snapshots` |
| `ai-radar-api-1` | Up | uvicorn `app.main:app`，端口 `127.0.0.1:8000`，`/readyz` 显示 database/redis ok |
| `ai-radar-worker-orchestration-1` | Up | Celery 队列 `orchestration`（并发 2） |
| `ai-radar-worker-collect-1` | Up | Celery 队列 `collect/analyze/knowledge/trend/report/maintenance`（并发 4） |
| `ai-radar-beat-1` | Up | Celery Beat（调度表待一期任务接入） |
| `ai-radar-frontend-1` | 未启动 | `frontend` profile；宿主 `npm run build` 已验证，Docker 镜像因 `node:20-alpine` 拉取超时未构建 |

## 信源健康检查结果（2026-12-14 全量 15 源）

执行命令：`python scripts/source_healthcheck.py --timeout 20 --interval 1.5`（User-Agent：`AIRadarBot/0.1 (+contact-pending)`）；完整报告见 [docs/source-health-report.json](docs/source-health-report.json)。

**汇总：ok 14 · degraded 1 · blocked 0 · broken 0**（GitHub Releases 已改用 GitHub API 并以 `GITHUB_TOKEN` 验证通过）

| 信源 | 等级 | 方式 | 结果 | 关键信息 |
|---|---|---|---|---|
| arXiv cs.AI | T1 | rss | ✅ ok | RSS 200，381 条，标题/链接/时间覆盖 100% |
| arXiv cs.CL | T1 | rss | ✅ ok | RSS 200，149 条，覆盖 100% |
| arXiv cs.LG | T1 | rss | ✅ ok | RSS 200，360 条，覆盖 100% |
| Hugging Face Daily Papers | T1 | html | ✅ ok | 页面 200，可提取正文 4732 字符 |
| OpenAI News | T1 | rss | ✅ ok | 自动发现 feed `https://openai.com/news/rss.xml`，1459 条，覆盖 100% |
| Anthropic News | T1 | html | ✅ ok | 页面 200，正文 15890 字符 |
| Google DeepMind Blog | T1 | rss | ✅ ok | 自动发现 feed `https://deepmind.google/blog/rss.xml`，100 条，覆盖 100% |
| Hugging Face Blog | T1 | rss | ✅ ok | 自动发现 feed `https://huggingface.co/blog/feed.xml`，937 条，覆盖 100% |
| GitHub Releases（重点仓库） | T1 | github_api | ✅ ok | `releases.atom` 被 `github.com/robots.txt` 的 `Disallow: /*.atom$` 禁止，按 Q20 改用 GitHub REST API `GET /repos/{owner}/{repo}/releases`；使用 `GITHUB_TOKEN` 认证（配额 5000 次/小时），抽查 `langchain-ai/langchain`、`langchain-ai/langgraph` 均 200，各返回 5 条，标题/链接/时间覆盖 100% |
| GitHub Trending | T1 | html | ✅ ok | 页面 200，正文 14533 字符 |
| 机器之心 | T2 | html | ⚠️ degraded | 页面 200，但返回「机器之心·数据服务」壳页（正文 120 字符），需 Playwright 渲染或专用接口，Collector 接入前需适配 |
| 量子位 | T2 | rss | ✅ ok | 自动发现 feed `https://www.qbitai.com/feed`，10 条，覆盖 100% |
| TechCrunch AI | T2 | rss | ✅ ok | 自动发现 feed `https://techcrunch.com/feed/`，20 条，覆盖 100% |
| Hacker News | T3 | api | ✅ ok | `https://hacker-news.firebaseio.com/v0/topstories.json` 200，返回 500 条；robots 允许 `/*.json$`（仅作热度信号） |
| Simon Willison's Weblog | T4 | rss | ✅ ok | 自动发现 feed `https://simonwillison.net/atom/everything/`，30 条，覆盖 100% |

说明：
- 检查期间发现标准库 `urllib.robotparser` 不支持通配符，会把 Hacker News 的 `Allow: /*.json$` 误判为禁止；已改为自实现的通配符匹配（`*`、`$`，最长匹配优先），并修正 API 类信源按实际请求路径判定 robots。
- GitHub Releases 已按 Q20 改用 GitHub API：健康检查调用 `/repos/{owner}/{repo}/releases`（抽查前 2 个重点仓库），不抓取被 robots 禁止的 atom 地址。已配置 `GITHUB_TOKEN`（只读细粒度 Token，保存在本地 `.env`，不入库、不提交）并验证通过；匿名访问仅 60 次/小时/IP（实测时曾因共享出口 IP 配额用尽而返回 403），认证后为 5000 次/小时。GitHub API 检查在网络抖动（连接重置）时会自动重试 1 次。Token 更换或配额变化后可单独复验：
  ```bash
  cd backend
  # 单源检查写入单独报告文件，避免覆盖全量 15 源报告
  .venv/Scripts/python.exe scripts/source_healthcheck.py --only github_releases --output ../docs/source-health-report.gh.json
  DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
    .venv/Scripts/python.exe scripts/seed_sources.py --update-existing --enable-from-report ../docs/source-health-report.gh.json
  ```
  说明：`seed_sources.py --update-existing --enable-from-report` 支持部分报告——报告中未出现的信源保持原启停状态，不会被误停用。
- 机器之心当前按 `ok/degraded` 规则保留启用；Collector 开发时需要为其配置 Playwright 渲染或找到受 robots 允许的接口。
- 本次检查的网络请求均遵守 robots.txt 与请求间隔；检查结果仅代表 2026-12-14 当次实测。

### 政策信源（2026-12-16）

| 信源（seed key） | 等级 | 方式 | 结果 | 说明 |
|---|---|---|---|---|
| EU AI Act（`eu_ai_act`） | T1 | html | ✅ ok | `https://artificialintelligenceact.eu/`，HTTP 200；直采 2 条成功 |
| NIST AI（`nist_ai`） | T1 | html | ✅ ok | `https://www.nist.gov/artificial-intelligence`，HTTP 200，解析正常 |
| 国家网信办（`cac_gov_cn`） | T1 | html | ✅ ok | `http://www.cac.gov.cn/`，HTTP 200；直采 2 条成功 |

```bash
cd backend
# 健康检查（默认只跑一期 15 源；政策源需加 --include-policy）
.venv/Scripts/python.exe scripts/source_healthcheck.py --include-policy \
  --only eu_ai_act,nist_ai,cac_gov_cn --output ../docs/source-health-report-policy.json
# 写入并启用政策源（报告中 ok/degraded 的源会被启用）
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe scripts/seed_sources.py --include-policy --update-existing \
  --enable-from-report ../docs/source-health-report-policy.json
```

政策源当前使用通用 HTML 启发式解析，标题粒度、编码与分页待逐源校准（TD-D25）；启用后 `sources` 共 18 个。

## 配置要点

全部配置通过环境变量注入，定义在 `backend/app/core/config.py`，模板见 `.env.example`。

| 配置组 | 说明 |
|---|---|
| `LLM_SMALL/MEDIUM/STRONG_*` | 三档模型路由：粗筛/摘要用小模型，实体抽取与评分用中档，规划/趋势解读/报告/问答/核查用强模型；供应商与模型名不写死在代码里 |
| `EMBEDDING_*` | bge-m3（1024 维）：默认 `EMBEDDING_PROVIDER=local_onnx`，直接加载 `EMBEDDING_MODEL_PATH=D:/models/bge-m3`（含 `onnx/model.onnx` + `tokenizer.json`），CPU 推理；Docker 中由 compose 挂载到 `/models/bge-m3` 并通过 `EMBEDDING_MODEL_PATH_DOCKER` 覆盖。也支持 `tei` 与 `openai_compatible`；更换模型/路径后执行 `scripts/reindex_embeddings.py` 重建索引 |
| `ANALYST_*` / `CHUNK_*` / `L4_DUPLICATE_THRESHOLD` | 分析流水线参数：批量上限（20）、粗筛字符数（1500）与质量下限（30）、分析正文上限（12000）、分块大小/重叠（800/100）、L4 余弦相似度阈值（0.95） |
| `CORS_ORIGINS` | 前端跨域来源（逗号分隔，默认 `http://localhost:3000,http://127.0.0.1:3000`）；生产按实际域名收紧 |
| `SCORING_VERSION` / `HEAT_FORMULA_VERSION` / `DETECTOR_VERSION` | 评分权重/阈值、热度系数、信号检测规则的版本号，随指标落库 |
| `POSTGRES_*` / `DATABASE_URL` / `REDIS_URL` | 数据库与消息队列（本地 PG 不设密码：`POSTGRES_HOST_AUTH_METHOD=trust`，连接串 `postgresql+psycopg://airadar@postgres:5432/airadar` 不含密码） |
| `S3_*` | 对象存储（原文快照仅内部使用，保留 180 天，默认不存全文） |
| `JWT_*` | 认证配置（Q6：内置邮箱密码 + JWT，不开放注册） |
| `LANGFUSE_*` | Langfuse 观测（US cloud 已验证）：`LANGFUSE_HOST` / `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY`（仅本地 `.env`）；`app/core/observability.py` 按 `DEVELOPMENT_PLAN.md` §6.9 / `docs/langfuse-trace-points.md` 上报 T-01~T-11、T-15、T-18~T-20（T-12~T-14、T-17 待 Knowledge/Trend）；冒烟脚本 `scripts/smoke_langfuse.py` |
| `ALERT_WEBHOOK_URL` | 信源停用、任务失败、预算超限等告警 |
| `SUBSCRIPTION_*` / `NOTIFICATION_*` | 订阅与通知：`SUBSCRIPTION_SCAN_DAYS`（2）、`NOTIFICATION_MAX_ATTEMPTS`（3）、`NOTIFICATION_RETRY_BACKOFF_SECONDS`（5）、`DEFAULT_USER_EMAIL`（无认证阶段的订阅归属） |
| `WEBHOOK_URL` / `WEBHOOK_SIGNING_SECRET` | 订阅通知 Webhook 与 HMAC 签名密钥（`X-AI-Radar-Signature: sha256=<hmac>`）；未配置时仅站内 |
| `SMTP_*` | 邮件通知（`SMTP_HOST/PORT/USER/PASSWORD/FROM/USE_TLS`）；未配置时邮件通道记 failed，不阻断站内 |
| `GITHUB_TOKEN` | GitHub REST API 凭据（Q20：GitHub Releases 信源）；只读细粒度 Token 即可，匿名 60 次/小时/IP，认证后 5000 次/小时。**已配置于本地 `.env`（不入库）** |
| `NEXT_PUBLIC_API_BASE_URL` | 前端访问后端的基地址（默认 `http://localhost:8000`），Next.js 构建期注入 |

版本化参数当前取值：`scoring_v1`（综合分 = 0.45·重要性 + 0.30·新颖度 + 0.25·可信度，阈值 40/60/75）；`heat_v1`（`heat = 12·ln(1+事件数) + 15·Σ来源权重 + 4·ln(1+star增速7d/100) + 2·ln(1+讨论量/100)`）。详见 `DEVELOPMENT_PLAN.md` §6.4、§6.2.5。

## 开发工作流

1. **以计划为依据**：设计开发前阅读 `DEVELOPMENT_PLAN.md` 对应章节，排期与风险看 `docs/IMPLEMENTATION-PLAN.md`；需要额外信息或遇到文档未定义事项时，先登记到 `docs/review-decisions.md` 提交人工确认，不得自行编造。
2. **从上游同步**：`CLAUDE.md`、`schema.sql`、`sources.md` 变更时，同步修订 `DEVELOPMENT_PLAN.md`（版本号递增并在文首记录变更摘要）。
3. **增量维护进度与需求矩阵**：每完成一项任务，在 `docs/PROGRESS.md` 追加进度与实测证据，在 `docs/REQUIREMENT_TRACEABILITY_MATRIX.md` 更新需求行状态、实现位置与验证结果并追加「增量更新记录」，发现/关闭技术债时同步 `docs/TECHNICAL-DEBT.md`；状态图例：✅ 已完成 / 🟡 部分完成 / ⬜ 未开始 / ⏸ 待人工审核。
4. **测试与质量**：新增代码需通过 `pytest` 与 `ruff`；信源适配器需配验收样本；更换模型或提示词必须跑评估回归（`eval_cases` / `eval_results`）。
5. **轨迹埋点**：Langfuse 埋点以已审核通过的 `docs/langfuse-trace-points.md`（T-01~T-24，已并入 `DEVELOPMENT_PLAN.md` §6.9）为准；必填项随对应里程碑实现并通过验收，新增或调整埋点须先更新清单并重新提交人工审核。
6. **提交约定**：不要提交 `.env`、密钥或快照数据；`.gitignore` 已排除。

## 路线图

| 阶段 | 内容 | 验收要点 |
|---|---|---|
| 阶段 0（W1） | 评审确认、工程地基、信源验证 | 见上文「当前状态」 |
| 阶段 1 / 一期（W2~W5） | 15 个信源 → 采集去重 → 摘要/分类/实体抽取 → 入库 → 语义检索问答 → 每日简报 | 端到端跑通（不含趋势/周报）；引用可回溯；断点续跑不产生重复数据 |
| 阶段 2 / 二期（W6~W8） | 事件聚类、趋势看板、周报自动生成、评估集与回归测试 | 事件计数、热度公式版本化、趋势结论附证据、回归可执行 |
| 阶段 3 / 三期（W9~W11） | 订阅追踪、知识图谱页、政策信源、更多信源、MCP 扩展 | 🟡 订阅推送/图谱/政策源/MCP 已交付；端到端验收语句沿用一期/二期实测，认证与评估金标属上线前 P1 |

## 免责与合规

- 抓取遵守 robots.txt、按域名限速、使用明确的 User-Agent；连续失败的信源自动停用。
- 默认只存储摘要与元数据（`sources.store_full_text=false`），原文快照仅内部使用，对外展示附原文链接。
- 不接入 X（Twitter）、微信公众号与付费墙正文。

