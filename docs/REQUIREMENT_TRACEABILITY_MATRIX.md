# AI Radar 需求追踪矩阵（Requirement Traceability Matrix）

- 版本：v3.2（2026-12-16 文档同步核对：NFR-TRACE-01、NFR-TRACE-02、NFR-COMP-02、NFR-QUAL-02 过期备注修正并升级为 ✅；刷新 NFR-TRACE-04、NFR-COST-03、NFR-OBS-01、NFR-OBS-03、NFR-ARC-01、NFR-QUAL-01、FR-API-08、DEV-07 备注；修正 NFR-OBS-03 对 T-16 的错误描述（T-16 为建议级「趋势指标计算与信号检测」，尚无独立 span，必填 17 项已全部落地）；评估用例/结果计数按实库核对为 64 / 146；计数 95：✅ 70 / 🟡 22 / ⬜ 3）
- 历史：v3.1（2026-12-16 阶段 3 三期实现：订阅 CRUD/匹配/频率闸门与站内/邮件/Webhook 通知（HMAC 签名 + 重试）、通知中心与订阅管理页、实体/主题图谱页与实体详情、3 个政策信源接入（健康 3/3 ok）、MCP Server 5 个只读工具、部署与运维手册；181 测试通过（168 单元 + 13 DB）；计数 95：✅ 66 / 🟡 26 / ⬜ 3）；v3.0（2026-12-16 阶段 2 二期实现：Knowledge Agent（事件/主题/知识四状态/待证实/实体归一）、Trend Agent（外部信号/每日指标/四类信号/证据化解读）、周报趋势章节与 Reviewer LLM fact_check、知识库与趋势 API/前端、评估集 importance_rank 与批次对比、T-12~T-14/T-17 埋点；158 单元 + 10 DB 集成通过；计数 95：✅ 61 / 🟡 26 / ⬜ 8）；v2.9（2026-12-16 修复 TD-D20：推理内容吃满 max_tokens 导致 content 为空时自动扩预算重试一次并累计 token，仍为空抛错；`test_llm_client.py` +3 用例，单元测试 141；计数不变 44/35/16）；v2.8（2026-12-16 评估集 v1 扩充：新增 `app/services/evaluation.py` 指标模块与 `tests/unit/test_evaluation.py`（10 用例，单元测试 138）；`scripts/eval_regression.py` 覆盖 qa/summary/classification/entity_extraction/dedup 五类并可 `--judge` 真实 LLM 判定；NFR-QUAL-01 与 FR-ANA-05 验证更新、NFR-TEST-01 计数刷新；状态计数不变 95：✅ 44 / 🟡 35 / ⬜ 16）；v2.7（2026-12-16 Embedding 切换为本地 ModelScope ONNX `D:/models/bge-m3`：`EmbeddingClient` 新增 `local_onnx` provider，`.env`/`.env.example`/Docker 挂载同步，新增 `scripts/reindex_embeddings.py` 并已重算 32 chunks；NFR-MODEL-01 🟡 → ✅，计数 95：✅ 44 / 🟡 35 / ⬜ 16；128 单元 + 7 DB 测试通过）；v2.6（2026-12-15 Langfuse 应用侧埋点 TD-09 部分完成：新增 observability.py + smoke_langfuse.py，落地 T-01~T-11、T-15、T-18~T-20 并经真实上报验证；NFR-OBS-01 更新、NFR-OBS-03 ⬜ → 🟡；128 单元测试）；v2.5（2026-12-15 2026-12-15 重新生成日报：run 81 生成 report_id 8（daily 2026-12-15，reviewing，9 条引用），Reviewer citation_check / dedup_check 均 pass（reviews id 23/24）；TD-D19 关闭；需求状态计数不变）；v2.4（2026-12-15 2026-12-15 开发进度对齐核对：复跑 120 单元 / 7 DB 集成 / ruff / 前端 tsc+build（13 条路由）全部通过；数据库计数刷新为 raw_documents 591 等；记录当前库 reports/reviews 表为空（TD-D19）；需求状态计数不变）；v2.3（2026-12-15 阶段 1 W4~W5：混合检索（RRF）+ 带引用问答、日报/周报基础版、Reviewer 规则校验、articles/sources/reports/reviews/search/qa API、前端资讯流/详情/检索问答/报告/信源/运行/审核页面、评估集 v1 检索回归；120 单元 + 7 DB 集成测试通过；进度 43/35/17）；v2.2（2026-12-15 文档拆分：`DEVELOPMENT_PLAN.md` 第 15~17 章迁至 `docs/IMPLEMENTATION-PLAN.md`；项目新增 `PROGRESS.md` 与 `TECHNICAL-DEBT.md`；本矩阵中 §15~§17 引用同步改为指向新文档，需求状态不变）；v2.1（2026-12-15：Analyst 分析流水线完成并实测——粗筛→分类/忠实摘要/证据校验/评分→分块向量化（Vector 类型/Embedding 客户端/jieba tsv）→L4 去重→实体关系落库；接入 Orchestrator/Registry/Celery analyze；真实模型分析 4 篇并验证关键词+向量检索；110 单元 + 6 DB 集成测试通过）；v2.0（2026-12-14：进入一期——Runtime/Agent Loop、Orchestrator 规划、LangGraph 编排（检查点 + 人工审核中断）、Collector（RSS/HTML/GitHub API/robots/限速/L1~L3 去重/失败停用）、Celery 任务与 Beat、运行追踪 API 完成并实测；99 单元 + 5 DB 集成测试通过）；v1.7（2026-12-14：补齐 `EMBEDDING_API_KEY` 后复测 4/4 通过，后端容器重建）；v1.6（2026-12-14：LLM/Embedding 冒烟实测 4/4 通过——DeepSeek `deepseek-flash` 三档 + 本机 Ollama `bge-m3`（openai_compatible，1024 维）；容器内经 `host.docker.internal` 验证通过；DEV-06 → ✅，阶段 0 完成）；v1.5（2026-12-14：阶段 0 收尾——Alembic 基线、Next.js 脚手架、冒烟脚本、CI 配置、后端容器构建启动）；v1.4（2026-12-14：`GITHUB_TOKEN` 复验通过，全量 15 源 14 ok / 1 degraded）；v1.3（Q20 改用 GitHub API）；v1.2（PG 建表 27 表 + 信源 15 行）；v1.1（Q19 轨迹埋点并入规范）；v1.0（初版，2026-12-14）
- 上游依据：`CLAUDE.md`（需求来源）、`DEVELOPMENT_PLAN.md`（设计条款，简称「计划」）、`sources.md`
- 维护方式：**增量更新**——每完成一项开发任务，更新对应需求行的「状态 / 实现位置 / 验证」，并在文末「增量更新记录」追加一条，同时刷新「进度总览」
- 关联评审：`docs/review-decisions.md`（Q1~Q20）、`docs/langfuse-trace-points.md`（T-01~T-24）

## 状态图例

| 标记 | 含义 |
|---|---|
| ✅ 已完成 | 实现产物已交付，且本地可执行的验证已通过（未覆盖的验证写在备注） |
| 🟡 部分完成 | 已有可交付的子项（表结构/配置/工具函数/脚本/脚手架），但该需求的核心功能或关键闭环尚未实现 |
| ⬜ 未开始 | 尚无实现产物（仅计划或表结构预留） |
| ⏸ 待人工审核 | 需人工确认后才能并入规范或继续实施 |

> 说明：表中的「实现位置」只列已存在的文件；「验证 / 测试」只列已验证通过的命令或测试文件（当前：181 个测试通过（168 单元 + 13 DB 集成）；`RUN_DB_TESTS=1` 启用 DB；ruff 通过）。

## 进度总览

- 最后更新：2026-12-16
- 统计口径：按「需求行」计数（子项合并计为一行）

| 分组 | 总数 | ✅ 已完成 | 🟡 部分完成 | ⬜ 未开始 | ⏸ 待人工审核 |
|---|---|---|---|---|---|
| FR-COL 资讯采集 | 6 | 6 | 0 | 0 | 0 |
| FR-ANA 内容理解与评分 | 5 | 4 | 1 | 0 | 0 |
| FR-KB 知识沉淀 | 7 | 7 | 0 | 0 | 0 |
| FR-TRD 趋势分析 | 4 | 4 | 0 | 0 | 0 |
| FR-RPT 报告生成 | 4 | 2 | 1 | 1 | 0 |
| FR-SUB 订阅追踪 | 3 | 2 | 1 | 0 | 0 |
| FR-RUN 运行时与 Agent | 3 | 2 | 1 | 0 | 0 |
| FR-API 接口 | 8 | 6 | 2 | 0 | 0 |
| FR-FE 前端页面 | 10 | 10 | 0 | 0 | 0 |
| FR-QA 质量校验（Review Layer） | 4 | 4 | 0 | 0 | 0 |
| NFR 约束与质量属性 | 29 | 12 | 15 | 2 | 0 |
| DATA 数据层 | 4 | 4 | 0 | 0 | 0 |
| DEV 阶段 0 工程项 | 8 | 7 | 1 | 0 | 0 |
| **合计** | **95** | **70** | **22** | **3** | **0** |

**阶段 0 完成度**：DEV 项 7/8 完成，1 项部分完成（DEV-08 CI 配置已就绪、未在托管平台运行）；DATA 层 4/4 完成。Docker 实测：postgres/redis/minio healthy，api/worker-orchestration/worker-collect/beat 运行中，`/readyz` 显示 database ok、redis ok、LLM 三档已配置、Embedding `bge-m3` 1024 维。
**一期（阶段 1）进展（2026-12-15）**：Runtime、LLM 三档路由、Orchestrator、LangGraph、Collector（L1~L3）、Analyst（L4/实体关系）、Celery、运行追踪 API 已完成；**W4~W5 亦完成**：混合检索（关键词 + 向量 RRF）、带引用问答（非 token 级 SSE）、日报/周报基础版（编号引用 + 待证实区块）、Reviewer 规则校验（引用/证据/去重）、articles/sources/reports/reviews/search/qa API、前端资讯流/详情/检索问答/报告/信源/运行/审核页面、评估集 v1 检索回归（Recall@5）。实测：报告任务 run 61 生成 9 篇日报、9 条引用、Reviewer 通过并进入 `waiting_review`；问答 API 真实 LLM 返回引用；前端资讯流/详情/检索/报告页面通过浏览器验证。尚未完成：Knowledge Agent（事件/主题/知识条目，二期）、Trend Agent（二期）、Langfuse 埋点、认证、专题报告/订阅、趋势与图谱前端。
**人工审核**：当前无待审核项。Q19（Langfuse 轨迹埋点清单）已于 2026-12-14 审核通过——全部采纳 T-01~T-24，并已并入 `DEVELOPMENT_PLAN.md` §6.9（v0.4）；埋点实施为 NFR-OBS-03（⬜ 未开始），随对应里程碑落地。

---

## 1. 功能需求（FR）

### 1.1 资讯采集（Collector）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-COL-01 | 按信源清单定时抓取 RSS、API 与网页，一期接入 15 个信源 | 核心功能 1 / 信源策略 | §6.2.2、§8、§11 | `app/collectors/adapters.py`（rss/github_api/html/signals_only）、`app/collectors/service.py`、`app/agents/collector.py`、`app/workers/tasks/collect.py`（`dispatch_due_sources` + Beat 每 5 分钟） | 实测 `dispatch_due_sources`：14 个到期信源全部 success（成稿 485 条 raw_documents）；API 任务 run 5（simonwillison 最多 2 条）succeeded；`test_collector.py`、`test_collector_db.py` | 一期 | ✅ | Playwright 适配器未实现；HTML 源为通用链接启发式，GitHub Trending 等站点后续可加专用选择器；Hacker News 按 `signals_only` 不产出文章 |
| FR-COL-02 | 提取正文、标题、作者、发布时间等元数据 | 核心功能 1 | §6.2.2、§11.2 | `app/collectors/adapters.py`（RSS/Atom、GitHub releases、HTML+trafilatura）、`app/collectors/service.py`（`raw_documents.title/published_at/raw_meta.author`、快照存 MinIO） | `test_collector.py`（RSS/GitHub/HTML 解析）；实测 389 条快照上传至 `s3://ai-radar-snapshots/raw/...` | 一期 | ✅ | RSS 与 GitHub 源元数据完整；HTML 源作者/发布时间常缺失，后续由 Analyst 补齐 |
| FR-COL-03 | 多级去重：URL 规范化、内容哈希、SimHash 近重复、向量相似度 | 核心功能 1 / 数据模型 | §6.2.2、§6.3 | `app/pipeline/url.py`（L1/L2）、`app/pipeline/dedup.py`（L3 SimHash 64 位 + 海明距离）、`app/collectors/service.py`（L1~L3 落库规则，Q14 保留重复记录并标记 `raw_meta.dedup`）、`app/agents/analyst.py`（L4：首 chunk 余弦 ≥0.95 → `articles.duplicate_of`） | `test_url.py`、`test_collector.py`、`test_collector_db.py`（L1/L2）、`test_analyst_db.py`（L4 相同正文判重且不写 chunks）；实测全量采集检出 18 条重复，Analyst 实测 L4 路径可执行 | 一期 | ✅ | L1~L4 均已实现；L4 以首 chunk 最近邻比较，跨语言改写召回需样本校准 |
| FR-COL-04 | 遵守 robots.txt 与请求频率限制，使用明确 User-Agent | 核心功能 1 / 项目约束 | §6.2.2、§11.2、§11.3 | `app/collectors/robots.py`（通配符 robots，健康检查与 Collector 共用）、`app/collectors/ratelimit.py`（DomainRateLimiter）、`app/collectors/service.py`（robots 禁止 → 停用并标记 `robots_allowed=false`） | `test_robots_rules.py`、`test_collector.py`（限速器）、`test_collector_db.py`（robots 禁止 → 停用）；健康检查全量实测 | 一期 | ✅ | robots 禁止或 HTTP 401/403 规则时直接停用该信源；UA 来自 `USER_AGENT` 配置 |
| FR-COL-05 | 记录每次抓取状态与失败原因（`crawl_runs`） | 核心功能 1 | §6.2.2、§11.2 | `app/collectors/service.py`（`crawl_runs.status/items_found/items_new/error/finished_at`）、`sources.last_status/last_fetched_at` | `test_collector_db.py`（success/failed 两种状态断言）；实测 14 条 crawl_runs + simonwillison 1 条均落库 | 一期 | ✅ | `signals_only` 信源记为 success 并在 `error` 注明原因 |
| FR-COL-06 | 连续失败的信源自动停用并告警 | 项目约束 / sources.md §九 | §6.2.2、§11.2、`docs/IMPLEMENTATION-PLAN.md` §2 | `app/collectors/service.py`（`consecutive_failures` 累加、达阈值置 `enabled=false`）、`app/services/alerts.py`（Webhook 告警） | `test_collector_db.py`（阈值 2 触发自动停用）、`test_collector.py` | 一期 | ✅ | 告警通过 `ALERT_WEBHOOK_URL` 发送，未配置时记录 warning 日志；成功抓取后失败计数清零 |

### 1.2 内容理解与价值评分（Analysis & Scoring）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-ANA-01 | 自动分类（模型、论文、工具、开源、融资、政策、应用、基础设施等） | 核心功能 2 | §6.2.3 | `app/agents/analyst.py`（`AnalysisResult.category` 枚举校验）、`app/prompts/analyst.py`（`ANALYZE_SYSTEM`） | `test_analyst_db.py`（T1 论文→`paper`、官方博客→`model`）；真实模型 4 篇分类：paper/model/tool 等 | 一期 | ✅ | 类别限定为 `model/paper/tool/open_source/funding/policy/application/infra/research/other`；无法归类时 `other` |
| FR-ANA-02 | 生成忠实摘要与要点，每个要点附原文证据 | 核心功能 2 / 项目约束 | §6.2.3、§6.2.7 | `app/agents/analyst.py`（忠实摘要 + `validate_key_points`）、`app/pipeline/evidence.py`（逐字子串校验，失败丢弃并审计）、`app/prompts/analyst.py` | `test_analyst_utils.py`（逐字证据/空白容错/丢弃原因）、`test_analyst_db.py`（编造证据被丢弃并写 `raw_meta.analysis.evidence_dropped`）；真实模型实测 2 条编造证据被丢弃 | 一期 | ✅ | 摘要与 `summary_zh` 落 `articles`；证据片段必须为原文连续子串（≥8 字） |
| FR-ANA-03 | 抽取实体与关系（公司、模型、人物、技术、仓库、论文、基准） | 核心功能 2 | §6.2.3 | `app/agents/analyst.py`（`ExtractionResult` + `_save_entities_and_relations`）、`app/prompts/analyst.py`（`EXTRACT_SYSTEM`） | `test_analyst_db.py`（实体/角色/关系落库，未知主体关系丢弃）；真实模型实测单篇产出 12 实体 / 8 关系 | 一期 | ✅ | 仅 `final_score ≥ 60` 才抽取（实体+关系）；实体按 `canonical_name` + 别名去重，关系限定枚举谓词 |
| FR-ANA-04 | 按重要性、新颖度、来源可信度综合评分，低分内容不进入深度分析 | 核心功能 2 / 项目约束 | §6.4 | `app/agents/analyst.py`（小模型粗筛 + `scoring_v1` 评分 + `decide()` 阈值）、`app/services/scoring.py` | `test_scoring.py`、`test_analyst_db.py`（81.65 featured / 38.75 rejected、低分不写 chunks、不抽取实体）；真实模型实测 52.5/55.5 分不进入抽取、80.45 分进入 | 一期 | ✅ | 粗筛不通过直接 rejected；final_score <40 丢弃，≥60 做实体关系抽取 |
| FR-ANA-05 | 可重跑：记录 `model_version`/`prompt_version`，支持换模型或提示词后批量重跑与对比 | 关键设计决策 5 / 评估与质量 | §4、§6.7、§12.1、S6 | `app/agents/analyst.py`（写 `articles.model_version` / `prompt_version`）、`app/db/models.py`（`article_chunks.embedding_model`、`eval_results.prompt_version`） | `test_models_schema.py`、`test_analyst_db.py`（断言 `model_version`/`prompt_version=analyst.v2`）；实测库中同时存在 `analyst.v1` 与 `analyst.v2` 文章；`scripts/eval_regression.py` 按 `model_version`/`prompt_version` 写 `eval_results`，可作为换模型后的重跑入口 | 二期 | 🟡 | 版本字段已写入、五类评估可重跑；批量重跑编排与结果对比报告未实现 |

### 1.3 知识沉淀（Knowledge Base）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-KB-01 | 文章、实体、主题、事件、关系的结构化存储 | 核心功能 3 / 数据模型 | §5、§6.2.4 | `schema.sql`、`app/db/models.py`（27 表）、`app/agents/analyst.py`（文章/chunks/实体/关系）、`app/agents/knowledge.py`（`events`/`article_topics`/`knowledge_items`） | `test_models_schema.py`、`test_analyst_db.py`、`test_phase2_db.py`（事件/主题/知识真实写入）；实测库 9 事件 / 42 主题 / 45 article_topics / 1 知识条目 | 二期 | ✅ | 六类结构均由 Agent 落库；事件归并与主题归并已实现 |
| FR-KB-02 | 同一事件的多篇报道合并为一个事件，以事件为单位统计热度 | 核心功能 3 / 关键设计决策 1 | §6.2.4、§6.2.5 | `app/agents/knowledge.py`（余弦 0.85 + 标题/实体重叠归并、质心增量、canonical T1 优先）、`app/services/heat.py`（只按事件数入公式） | `test_heat.py`、`test_phase2_db.py`（两篇同事件合并、事件计数与来源数更新）；实测 9 事件、7 corroborated / 2 unverified | 二期 | ✅ | 归并阈值待真实转载样本校准（见 TECHNICAL-DEBT TD-D21） |
| FR-KB-03 | 沉淀事实、定义、时间线等知识条目，带版本、有效期与可信度 | 核心功能 3 | §6.2.4、§6.6 | `app/agents/knowledge.py`（`_write_knowledge`/`_create_item`）、`app/db/models.py`（`knowledge_items`/`knowledge_citations`） | `test_phase2_db.py`（知识条目 + 强制 citation）；实测 1 条 fact（score ≥ 75）+ 1 条引用 | 二期 | ✅ | 条目带 confidence / valid_from / supersedes_id；kind 当前以 fact/summary 为主，definition/timeline/comparison 未单独生成 |
| FR-KB-04 | 新旧知识冲突时标记 `superseded` 或 `disputed`，过期知识标记 `outdated` | 核心功能 3 / 关键设计决策 3 | §6.2.4、§6.6 | `app/agents/knowledge.py`（来源等级/时间比较判 supersede，歧义时 LLM `CONFLICT_JUDGE_SYSTEM` 判 contradicted → disputed；`reconcile` 标记 `valid_to` 到期为 outdated） | `test_phase2_db.py`、`test_knowledge_utils.py`；`reconcile` 集成覆盖 | 二期 | ✅ | 语义冲突判定仅在「同实体+同主题+同标题」时触发，覆盖面有限（TD-D23） |
| FR-KB-05 | 每条知识可回溯原文；仅有 T3/T4 来源的事件标记「待证实」，不得直接写入事实类知识条目 | 核心功能 3 / 项目约束 / 信源策略 | §6.2.4、§6.6、S2 | `app/agents/knowledge.py`（`verification_status`：全 T3/T4 → unverified，≥2 一手源 → confirmed；unverified 事件只写 `kind=summary` 且加「【待证实】」前缀）、`knowledge_citations` 强制 ≥1 引用 | `test_knowledge_utils.py`（证实状态规则）、`test_phase2_db.py`（T3 事件 unverified） | 二期 | ✅ | 实测 2 个 unverified 事件未产出 fact |
| FR-KB-06 | 语义加关键词的混合检索 | 核心功能 3 / 技术栈 | §6.5、Q3 | `app/services/search.py`（RRF k=60、关键词 OR 查询、按文章去重）、`app/core/embeddings.py`、`app/api/v1/search.py` | `test_phase1_utils.py`（RRF/tsquery/去重）、`test_phase1_db.py`（关键词+向量命中）、`scripts/eval_regression.py`（Recall@5 100%）；前端 `/qa` 检索通过浏览器验证 | 一期 | ✅ | 向量不可用时自动降级关键词；RRF 融合与 `/search` 已上线 |
| FR-KB-07 | 带引用的问答 | 核心功能 3 | §6.5、§7.2 | `app/agents/report.py`（`qa`）+ `app/services/search.py`（`answer_question`） | 真实 LLM run 60 返回 2 条引用；`test_phase1_db.py` | 一期 | ✅ | 引用校验与无证据拒答已实现；SSE 为整段 delta（TD-D17） |

### 1.4 趋势分析（Trend Analysis）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-TRD-01 | 按主题与实体生成每日热度指标 | 核心功能 4 | §6.2.5、§8.3 | `app/agents/trend.py`（`_compute_metrics` 主题/实体指标 upsert，支持回溯 14 天）、`app/db/models.py`（`topic_metrics_daily`/`entity_metrics_daily`） | `test_phase2_db.py`（指标写入且 heat>0）；实测 43 主题日 + 47 实体日 | 二期 | ✅ | 指标按 `(id, metric_date)` 幂等 upsert；每日 00:30 Beat |
| FR-TRD-02 | 热度综合事件数、来源权重、GitHub star 增速、社区讨论量 | 核心功能 4 / 关键设计决策 2 | §6.2.5 | `app/services/heat.py`（`heat_v1`：a=12、b=15、c=4、d=2）、`app/collectors/external.py`（GitHub stars/forks + HN points/comments）、`app/agents/trend.py`（星增速 7 日窗口、讨论量 7 日累计） | `test_heat.py`、`test_external_signals.py`、`test_phase2_db.py`（外部信号采集） | 二期 | ✅ | 当前外部信号仅 GitHub/HN，HF/Reddit 待接（TD-D22）；系数归一化口径待 Q5 校准 |
| FR-TRD-03 | 发现新兴话题、异常飙升与衰退，识别实体共现与技术演进脉络 | 核心功能 4 | §6.2.5 | `app/agents/trend.py`（`_detect`：emerging/surging/declining/co_occurrence）、`app/services/trends.py`（阈值判定/提升度） | `test_trend_utils.py`（阈值/共现）、`test_phase2_db.py`（3 事件样本产出 emerging 且 evidence 非空） | 二期 | ✅ | BERTopic 候选簇发现未实现（TD-D21）；真实库单日数据未达阈值，信号 0 符合预期 |
| FR-TRD-04 | 趋势结论必须附证据文章，不允许无出处的判断 | 核心功能 4 / 项目约束 | §6.2.5 | `app/agents/trend.py`（`_save_signals` 丢弃无 evidence 信号；`_explain` 校验解释含 `[article_id]`，否则回退模板）、`app/prompts/trend.py` | `test_trend_utils.py`、真实强模型解读实测（含 `[14][16][21]`，证据不足时明确「不作判断」） | 二期 | ✅ | 解读文本 token 计入 agent_runs；T-17 generation 已上报 |

### 1.5 知识生成 / 报告（Report Generation）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-RPT-01 | 单条资讯解读与重点推荐 | 核心功能 5 | §6.2.6 | — | — | 一期 | ⬜ | 日报已含 Top 要闻与评分排序；单篇解读接口未实现 |
| FR-RPT-02 | 每日简报 | 核心功能 5 / MVP 路线 | §6.2.6、§8.3 | `app/agents/report.py`（模板化日报 + 引用 + 待证实区块）、`app/workers/tasks/report.py`（Beat 07:30）、`/api/v1/reports` | `test_phase1_db.py`（日报生成/引用/Reviewer 通过）；实测 run 61 生成 9 篇日报并进入 `waiting_review` | 一期 | ✅ | 报告状态 `reviewing`，人工 publish；暂未使用强模型撰写；2026-12-15 对齐核对后重新触发 run 81 复现 report_id 8（daily 2026-12-15，9 引用，Reviewer 两项 pass，TD-D19 关闭） |
| FR-RPT-03 | 每周周报、专题综述 | 核心功能 5 / MVP 路线 | §6.2.6、§8.3 | `app/agents/report.py`（weekly 模板 + `_load_insights` 趋势信号/知识沉淀章节）、`app/workers/tasks/report.py`（周一 07:30） | `test_phase1_utils.py`、`test_report_insights.py`（周报章节与引用改写）、`test_orchestrator.py` | 二期 | 🟡 | 周报含趋势与知识章节；专题综述与 LLM 编辑视角未实现 |
| FR-RPT-04 | 所有报告带编号引用 `[n]`，对外展示附原文链接 | 核心功能 5 | §6.2.6、§6.2.7 | `app/agents/report.py`（`[n]` + `report_citations`）、`app/agents/reviewer.py`（编号连续/悬空校验）、前端报告详情 | `test_phase1_utils.py`、`test_phase1_db.py`（悬空引用→fail） | 二期 | ✅ | 引用列表含原文链接；Reviewer citation_check 通过 |

### 1.6 持续追踪（Subscription & Tracking）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-SUB-01 | 用户可订阅主题、实体、关键词或信源 | 核心功能 6 | §6、§7.5、S1 | `app/services/subscriptions.py`（校验/匹配）、`app/api/v1/subscriptions.py`（CRUD）、`app/db/models.py`（`subscriptions`） | `test_subscriptions_utils.py`、`test_phase3_db.py`（keyword/topic/source 命中、低分不命中、去重）；`/subscriptions` CRUD 接口 | 三期 | ✅ | 无认证阶段订阅归属默认系统用户；接入认证后改为当前用户 |
| FR-SUB-02 | 有新进展且分数达标时按频率推送（站内、邮件、Webhook） | 核心功能 6 | §6、§7.5、§8、S10 | `app/services/subscriptions.py`（`match_and_notify` 频率闸门 + `deliver_pending`：in_app/email/webhook、HMAC 签名、重试与 `attempt_count`）、Beat 每 10 分钟匹配 / 每 2 分钟投递 | `test_phase3_db.py`（in_app sent、webhook 签名、失败重试与上限）；`test_subscriptions_utils.py`（签名/校验） | 三期 | ✅ | 邮件依赖 SMTP 配置、Webhook 依赖 `WEBHOOK_URL`；未配置时记为 failed 并保留错误 |
| FR-SUB-03 | 订阅对象出现重大变化时自动更新相关知识条目 | 核心功能 6 | §6.6、§6.2.8 | `app/agents/knowledge.py`（superseded/disputed/outdated 由来源等级/时间与 LLM 冲突判定驱动） | `test_phase2_db.py`、`test_knowledge_utils.py` | 三期 | 🟡 | 知识条目随新证据自动更新；「重大变化→订阅通知」专用通道未实现（TD-D24） |

### 1.7 运行时与 Agent（项目约束 / 架构设计）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-RUN-01 | Orchestrator 意图识别、任务规划、依赖分析与调度（含复合任务 DAG） | 架构设计 / 项目约束 | §6.1.2、§6.2.1 | `app/agents/orchestrator.py`（规则模板 + 强模型 Agent Loop 回退、参数提取、knowledge 意图、composite 链路 collect→analyze→knowledge→(trend)→report→reviewer）、`app/agents/schemas.py`（DAG 校验/防环）、`app/graph/builder.py` | `test_orchestrator.py`（意图/模板/DAG 环检测/LLM 回退/参数提取/二期链路）、`test_collector_db.py`（composite 端到端） | 二期 | ✅ | trend 意图按目标细分 capture/metrics/detect/weekly；订阅意图仍为三期 |
| FR-RUN-02 | 专业 Agent：Collector / Analyst / Knowledge / Trend / Report / Reviewer 及共享 Runtime（Agent Loop、工具权限、重试、上下文压缩） | 架构设计 / 项目约束 | §6.1.1、§6.2 | `app/runtime/`、`app/core/llm.py`、`app/agents/{collector,analyst,knowledge,trend,report,reviewer}.py`、`app/agents/registry.py` | `test_runtime_loop.py`、`test_llm_client.py`、`test_analyst_db.py`、`test_phase1_db.py`、`test_phase2_db.py` | 一期起 | ✅ | 六个专业 Agent 均已实现并注册；订阅类动作仍为三期 |
| FR-RUN-03 | 断点恢复与人工抽检中断（LangGraph checkpointer + `interrupt` + `agent_runs.checkpoint`） | 关键设计决策 6 / 架构设计 | §6.1.1、§6.1.2、§6.1.3 | `app/graph/builder.py`（`human_review` interrupt 节点、finalize 写 `agent_runs.checkpoint`）、`app/graph/checkpointer.py`（PostgresSaver 自动 setup / InMemorySaver）、`app/services/runs.py`（execute/resume） | `test_collector_db.py`（composite 计划 → waiting_review → approve 成功 / reject 失败；failed 以新线程重试逻辑）；实测 collect 运行使用 PostgresSaver，自动创建 4 张 checkpoint 表 | 一期 | 🟡 | 中断与恢复流程已在内存检查点下端到端测试；跨进程 waiting_review → API resume 经 Celery 的联调待后续验证 |

### 1.8 FastAPI 接口（计划 §7）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-API-01 | 任务接口：创建/列表/详情/步骤/SSE 流式/取消/恢复 | 待补充 4 | §7.1 | `app/api/v1/runs.py`、`app/services/runs.py` | 实测：POST `/api/v1/runs` 201 并入队、GET 详情/列表、GET `/steps`、GET `/stream` 输出 step/status 事件、状态不符时 resume 返回 409；`test_runs_db` 逻辑由集成测试覆盖服务层 | 一期 | ✅ | 认证尚未接入（`/auth/*` 见 FR-API-08）；resume 的等待态恢复通过 Celery `resume_agent_run` 入队 |
| FR-API-02 | 资讯接口：资讯流筛选、文章详情 | 前端页面 / 待补充 4 | §7.2 | `app/api/v1/articles.py`（`GET /articles` 筛选/分页、`GET /articles/{id}` 含要点/实体/事件/引用报告） | `test_phase1_db.py`（列表/详情 API）；前端资讯流与详情页浏览器验证通过 | 一期 | ✅ | 支持分类/信源/主题/实体/日期/最低分/关键词/状态筛选 |
| FR-API-03 | 检索与问答接口：`/search`、`/qa`（含流式） | 待补充 4 | §7.2 | `app/api/v1/search.py`、`app/services/search.py` | `test_phase1_db.py`（ReportAgent qa 引用）、真实 LLM 问答 API 实测（run 60）；前端 `/qa` 检索通过浏览器验证 | 一期 | ✅ | `/qa` 支持 SSE 事件（当前为整段 answer 的单次 delta，非 token 级流式） |
| FR-API-04 | 知识库/实体/主题/图谱接口 | 前端页面 | §7.3 | `app/api/v1/knowledge.py`、`app/api/v1/entities.py`（entities/relations/topics/graph） | OpenAPI 已注册；`TestClient` 实测 `/knowledge` `/entities` `/topics` `/graph` 均 200 | 二期/三期 | ✅ | 图谱接口返回 depth≤2 子图；图谱前端页属三期 |
| FR-API-05 | 趋势接口：概览、信号、主题/实体指标 | 前端页面 | §7.4 | `app/api/v1/trends.py` | `TestClient` 实测 `/trends/overview`、`/trends/signals`、`/trends/metrics/*` 200 | 二期 | ✅ | 前端 `/trends` 已接入 |
| FR-API-06 | 报告、订阅、通知、Webhook 回调接口 | 待补充 4 / 前端页面 | §7.5 | `app/api/v1/reports.py`、`app/api/v1/subscriptions.py`（`/subscriptions` CRUD、`/subscriptions/run`、`/notifications`、`/notifications/read`） | `test_phase1_db.py`（报告 API）、`test_phase3_db.py`（订阅匹配/通知）、OpenAPI 已注册 | 一期/三期 | ✅ | Webhook 回调（入站）未实现；当前为出站推送 + HMAC 签名 |
| FR-API-07 | 信源管理、采集任务、人工审核、评估接口 | 待补充 4 / 前端页面 | §7.6 | `app/api/v1/sources.py`（列表/启停/间隔/手动采集/采集记录）、`app/api/v1/reviews.py`（队列/提交）、`scripts/eval_regression.py`（评估脚本） | `test_phase1_db.py`（sources/pending reviews API）；浏览器验证信源/审核页；评估脚本 Recall@5 100% | 一期/二期 | 🟡 | 信源/审核接口与评估脚本已完成；评估用例管理/触发 API 未实现 |
| FR-API-08 | 认证与系统健康检查（`/healthz`、`/readyz`、`/auth/*`、`/me`） | 技术栈 / 待补充 6 | §7.7 | `app/main.py`（`/healthz`、`/readyz`）、`app/api/v1/router.py`（`/api/v1/meta/scoring`、`/api/v1/meta/heat`） | `backend/tests/unit/test_health_api.py` | 阶段 0 / 一期 | 🟡 | 健康检查与配置元信息接口完成（`/readyz` 实测 ok）；认证接口（`/auth/*`、`/me`）未实现（TD-08） |

### 1.9 前端页面（【前端页面】+ 计划 §10）

> 前端脚手架与占位路由已建立（见 DEV-07）；以下页面的业务功能均未实现，全部为 ⬜。

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-FE-01 | 资讯流（可筛选） | 前端页面 | §10 | `frontend/src/app/articles/page.tsx` | `npm run build`；浏览器验证 9 行数据与筛选 | 一期 | ✅ | 分类/评分/关键词/分页 |
| FR-FE-02 | 文章详情 | 前端页面 | §10 | `frontend/src/app/articles/[id]/page.tsx` | 浏览器验证摘要/要点证据/实体/引用报告 | 一期 | ✅ | 原文链接外跳 |
| FR-FE-03 | 知识库检索与问答 | 前端页面 | §10 | `frontend/src/app/qa/page.tsx` | 浏览器验证混合检索 10 条结果；QA 引用卡片 | 一期 | ✅ | 知识条目检索待二期 |
| FR-FE-04 | 实体与主题图谱页 | 前端页面 | §10 | `frontend/src/app/graph/page.tsx`、`app/entities/[id]/page.tsx` | `npm run build`；ECharts 力导向图（实体/主题、1~2 跳）+ 实体详情（关系/文章） | 三期 | ✅ | `/graph` 与 `/entities/{id}` 接 `/graph`、`/entities/{id}` API |
| FR-FE-05 | 趋势看板 | 前端页面 | §10 | `frontend/src/app/trends/page.tsx` | `npm run build`（14 路由）；概览统计 + ECharts 热度/事件曲线 + 信号表 | 二期 | ✅ | 信号证据以 article 链接展示 |
| FR-FE-06 | 报告列表 / 报告详情（含发布） | 前端页面 | §10 | `frontend/src/app/reports/page.tsx`、`reports/[id]/page.tsx` | `npm run build`；浏览器验证列表页；发布按钮接 `/publish` | 一期 | ✅ | 报告正文以 Markdown 原文展示 |
| FR-FE-07 | 订阅管理（含通知列表） | 前端页面 | §10 | `frontend/src/app/subscriptions/page.tsx`、`app/notifications/page.tsx` | `npm run build`；订阅 CRUD + 立即匹配投递；通知中心支持未读筛选与标记已读 | 三期 | ✅ | — |
| FR-FE-08 | 信源与采集任务管理 | 前端页面 | §10 | `frontend/src/app/sources/page.tsx` | `npm run build`；启停/间隔/立即采集接 API | 一期 | ✅ | 采集记录接口已备 |
| FR-FE-09 | Agent 运行追踪 | 前端页面 | §10 | `frontend/src/app/runs/page.tsx` | `npm run build`；创建任务/步骤抽屉接 API | 一期 | ✅ | SSE 实时流待接入 |
| FR-FE-10 | 人工审核台 | 评估与质量 / 架构设计 | §10 | `frontend/src/app/reviews/page.tsx` | 浏览器验证审核队列与结论按钮 | 三期（一期已做基础版） | ✅ | 通过/需修订/驳回已接 API |

### 1.10 质量校验（Review Layer，架构设计 / 评估与质量）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| FR-QA-01 | 事实校验：摘要、知识条目、报告内容对照引用原文是否被支持 | 架构设计 / 评估与质量 | §6.2.7、§12.2 | `app/agents/reviewer.py`（规则通道 + `review_report_facts` LLM 逐句核查）、`app/agents/knowledge.py`（知识条目强制 citation） | `test_phase1_db.py`、`test_report_insights.py`（核查抽样）、`test_phase2_db.py`（知识引用） | 一期起 | ✅ | LLM 通道失败时降级为 pass 并记录 skipped，不阻断规则通道；抽查上限 `REPORT_FACT_CHECK_SENTENCES` |
| FR-QA-02 | 引用核查：引用存在、编号连续、证据片段匹配、知识引用非空 | 项目约束 / 评估与质量 | §6.2.6、§6.2.7 | `app/agents/reviewer.py`（`review_report_citations`）、`app/api/v1/reports.py`（发布前检查） | `test_phase1_db.py`（悬空引用→fail）、`test_phase1_utils.py` | 一期 | ✅ | 报告引用编号连续/悬空/文章存在性已校验 |
| FR-QA-03 | 人工抽检：审核队列、人工结论写入 `reviews`（`reviewer_type='human'`） | 评估与质量 / Q17 | §6.2.7、§12.2 | `app/api/v1/reviews.py`（pending + submit）、前端 `/reviews` | `test_phase1_db.py`（pending API）；浏览器验证审核台页面 | 一期起 | ✅ | 抽检队列与人工结论已可用；权限待认证接入 |
| FR-QA-04 | 去重校验：重复文章 / 重复事件 / 重复知识条目检测 | 核心功能 1 / 架构设计 | §6.2.7、§6.3 | `app/agents/reviewer.py`（article `duplicate_of` 检查） | `test_phase1_db.py`（dedup_check） | 二期 | ✅ | L4 已产出 `duplicate_of`，Reviewer 规则校验；事件/知识条目去重随二期 |

---

## 2. 非功能需求与项目约束（NFR）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| NFR-ARC-01 | Orchestrator 使用模型驱动的 Agent Loop，外围由 Runtime 管理执行、状态、工具权限和恢复机制 | 项目约束 / 架构设计 | §6.1.1、§6.1.2 | `app/runtime/loop.py`、`app/runtime/tools.py`、`app/agents/orchestrator.py`、`app/graph/builder.py` | `test_runtime_loop.py`、`test_orchestrator.py`、`test_collector_db.py` | 一期 | 🟡 | Agent Loop、预算/步数、工具白名单、重试、上下文压缩、状态恢复已实现；Langfuse 埋点已接入（T-01~T-05 等，见 NFR-OBS-03）；余项为 `cost_usd`/`modelId`（TD-09）与写操作统一封装为 Agent 工具（见 NFR-ARC-03） |
| NFR-ARC-02 | 状态流转由 LangGraph 负责，Agent Loop 只负责单节点推理与工具调用，不重复管理同一份状态 | 项目约束 | §2.2、§6.1 | `app/graph/state.py`（RadarState）、`app/graph/builder.py`（节点间流转）、`app/runtime/loop.py`（节点内循环，不感知图状态） | `test_collector_db.py`（计划节点循环、interrupt/resume 流转）；代码边界审查 | 一期 | 🟡 | 边界已按设计落地；LangGraph 检查点（PostgresSaver）与 `agent_runs.checkpoint` 摘要字段并行保留，以 checkpointer 为恢复依据 |
| NFR-ARC-03 | 统一的知识数据层管理资讯、实体、事件与知识状态，专业 Agent 通过工具读写 | 项目约束 / 架构设计 | §2.2、§6.2 | `app/db/models.py`（统一数据层模型）、`app/runtime/tools.py`（`get_sources`/`get_recent_stats` 只读工具 + 白名单）、`app/collectors/service.py`、`app/agents/analyst.py`（写 articles/chunks/entities/relations） | `test_models_schema.py`、`test_runtime_loop.py`（权限）、`test_collector_db.py`、`test_analyst_db.py` | 一期 | 🟡 | 数据层与工具白名单已实现；Collector/Analyst 写操作在服务与 Agent 内部函数层，后续统一封装为 Agent 工具 |
| NFR-ARC-04 | 断点恢复：`agent_runs.checkpoint` 保存 LangGraph 状态，失败后从中断步骤继续 | 关键设计决策 6 | §6.1.1、§6.1.2 | `app/graph/checkpointer.py`、`app/graph/builder.py`（finalize 写 `checkpoint`）、`app/services/runs.py`（`resume_run`：waiting_review 以人工决定续跑；failed 新线程重跑） | 集成测试：waiting_review → resume 通过/驳回；实测 PostgresSaver 在 PG 自动建表并保存检查点 | 一期 | 🟡 | 失败重试当前为「新线程重跑」而非从失败节点精确续跑，后续可细化 |
| NFR-ARC-05 | Celery 任务保证幂等 | 关键设计决策 6 / 技术栈 | §8.1、§8.2 | `app/workers/celery_app.py`（acks_late/prefetch=1/队列路由/Beat 每 5 分钟派发）、`app/workers/tasks/collect.py`（Redis 锁 `lock:collect:{source_id}` + 到期扫描）、`app/workers/tasks/orchestration.py`、`app/collectors/service.py`（`url_hash` 唯一 + L1 查重） | `test_collector_db.py`（重复采集 0 新增）；实测任务派发与执行 | 一期 | ✅ | 重复派发由 Redis 锁 + URL 去重兜底；`agent_steps(run_id, step_no)` 唯一保证步骤不重复 |
| NFR-TRACE-01 | 以事件而非文章计数，避免转载放大趋势统计 | 关键设计决策 1 | §6.2.5、§6.3 | `app/services/heat.py`（`event_count` 为唯一计数项）、`app/agents/knowledge.py`（事件聚类/归并） | `test_heat.py`（`test_event_count_is_log_scaled`）、`test_phase2_db.py`（同事件多篇报道归并、事件计数更新） | 二期 | ✅ | 公式侧仅统计事件；事件归并由 Knowledge Agent 实现（FR-KB-02）；归并阈值校准见 TD-D21 |
| NFR-TRACE-02 | 摘要、要点、趋势结论、知识条目必须可回溯原文，无出处的内容不得入库 | 项目约束 / 关键设计决策 | §6.2.3、§6.2.6、§6.2.7、§12.2 | `app/pipeline/evidence.py`（逐字子串校验）、`app/agents/analyst.py`（丢弃无出处要点并写 `agent_steps`/`raw_meta`）、`app/agents/{knowledge,trend,report,reviewer}.py`（知识条目强制 citation、趋势 `[article_id]` 校验、报告引用编号校验） | `test_analyst_utils.py`（3 类丢弃原因）、`test_analyst_db.py`（编造证据不入库）、`test_trend_utils.py`、`test_report_insights.py`、`test_phase1_db.py`（悬空引用→fail）、`test_phase2_db.py`（知识条目强制 citation）；真实模型实测两篇报道共 4 条编造证据被丢弃 | 一期起 | ✅ | 要点逐字证据、知识条目 citation、趋势结论 `[article_id]` 证据与报告引用编号校验均已强制（FR-ANA-02、FR-KB-05、FR-TRD-04、FR-RPT-04） |
| NFR-TRACE-03 | 仅有 T3/T4 来源的事件标记为「待证实」，不得直接写入事实类知识条目 | 项目约束 / 信源策略 | §6.2.4、§6.6、S2 | `app/agents/knowledge.py`（`verification_status` + unverified 只写 summary 并加「【待证实】」） | `test_knowledge_utils.py`、`test_phase2_db.py`（T3 事件 unverified、未产出 fact） | 二期 | ✅ | 实测 2 个 unverified 事件 |
| NFR-TRACE-04 | 热度公式版本化，系数放配置并记录版本 | 关键设计决策 2 | §6.2.5、S3 | `app/services/heat.py`（`HEAT_FORMULA_VERSION='heat_v1'`）、`app/core/config.py`（`heat_formula_version`）、指标表 `heat_formula_version` 列 | `test_heat.py`、`test_models_schema.py`、`test_health_api.py`（`/meta/heat`）、`test_phase2_db.py`（指标写入且 heat>0） | 二期 | 🟡 | 版本常量、配置项与落库字段就绪，指标写入已实现（`heat_v1` 写入主题/实体指标表，实测 43/47 行）；系数仍为 `HeatFormula` 代码内默认值（12/15/4/2），未从配置读取 |
| NFR-COMP-01 | 默认只存摘要与元数据（`sources.store_full_text=false`），原文快照仅内部使用，对外展示附原文链接 | 项目约束 / 信源策略 | §1.3、§11.4、Q16 | `app/agents/analyst.py`（仅 `store_full_text=true` 写 `body_text`）、前端文章/报告详情（原文外链） | `test_analyst_db.py`（`body_text is None`）；浏览器验证原文链接；PG 15 源均为 false | 一期 | ✅ | 默认不存全文、快照仅内部分析使用、对外展示原文链接 |
| NFR-COMP-02 | 抓取必须遵守 robots.txt、域名限速与明确的 User-Agent；连续失败的信源自动停用并告警 | 项目约束 / sources.md §九 | §6.2.2、§11.2、§11.3 | `app/collectors/robots.py`（通配符 robots，健康检查与 Collector 共用）、`app/collectors/ratelimit.py`（域名限速）、`app/collectors/service.py`（robots 禁止/连续失败停用）、`app/services/alerts.py`（Webhook 告警）、`source_healthcheck.py`、`app/core/config.py`（合规默认值） | `test_robots_rules.py`、`test_collector.py`（限速器）、`test_collector_db.py`（robots 禁止→停用、连续失败阈值自动停用）；全量 15 源实测最终 14 ok / 1 degraded（机器之心）/ 0 blocked / 0 broken | 一期 | ✅ | 按 Q20 改用 GitHub REST API 并保留 robots 合规；采集执行侧 robots/限速/UA/失败停用与告警已实现（见 FR-COL-04/06） |
| NFR-COST-01 | 低价值内容走小模型粗筛，仅高分内容进入深度分析 | 项目约束 / 关键设计决策 4 | §6.2.3、§6.7 | `app/agents/analyst.py`（小模型粗筛 + `decide()` 阈值 40/60/75）、`app/services/scoring.py` | `test_scoring.py`、`test_analyst_db.py`（粗筛拒绝 / 低分拒绝 / 仅 ≥60 抽取）；真实模型实测低分文章不进入抽取 | 一期 | ✅ | 粗筛质量下限 30，final_score <40 直接 rejected |
| NFR-COST-02 | 每次任务设置 token 预算与最大步数 | 项目约束 | §6.1.2、S5 | `app/runtime/loop.py`（预算/步数硬限制）、`app/agents/analyst.py`（每篇检查预算/步数）、`app/core/config.py`、`schema.sql`/`models.py`（`agent_runs.token_budget`/`max_steps`） | `test_runtime_loop.py`（`BudgetExceeded`/`MaxStepsExceeded`）、`test_models_schema.py` | 一期 | ✅ | 运行时强制执行；分析批次累计 tokens 写 `agent_runs.tokens_used` |
| NFR-COST-03 | 模型路由：粗筛与摘要用小模型，深度分析、趋势解读与周报用强模型 | 关键设计决策 4 / 技术栈 | §6.7、Q2 | `app/core/config.py`（`LLM_SMALL/MEDIUM/STRONG_*`）、`app/core/llm.py`（三档路由）、`app/agents/analyst.py`（粗筛 small / 分析·抽取 medium）、`app/agents/orchestrator.py`（规划 strong）、`app/agents/trend.py`（趋势解读 strong） | `test_llm_client.py`、`test_smoke_llm.py`、冒烟实测 4/4；`test_analyst_db.py`（按 tier 调用断言）；真实模型实测三档均可用；真实强模型趋势解读实测（T-17） | 一期起 | 🟡 | 粗筛/分析/规划/趋势解读已按档位路由；日报/周报正文仍为模板化（`generation_method=template`），未用强模型撰写（TD-04） |
| NFR-COST-04 | 成本可观测与上限控制：token/成本写入 `agent_runs` 与 Langfuse，单篇成本目标 ≤ 0.2 元 | 关键设计决策 4 / 评估与质量 | §6.7、§12.3 | `schema.sql`（`agent_runs.tokens_used/cost_usd`、`agent_steps.tokens_in/out`）、`config.py`（`langfuse_*`） | `test_models_schema.py` | 一期 | 🟡 | 字段与配置就绪；计量、归集与单价表未实现 |
| NFR-MODEL-01 | Embedding 支持中英文混合检索（bge-m3，1024 维）；更换模型时同步修改所有 `vector(1024)` 字段并重建索引 | 技术栈 / Q3 | §4、§5 S6、§14.2 | `app/db/base.py`（`EMBEDDING_DIM=1024`、`Vector` 类型读写）、`app/core/embeddings.py`（`local_onnx`/OpenAI 兼容/TEI、批量降级、维度校验）、`app/pipeline/tokenizer.py`、`scripts/smoke_llm.py`、`scripts/reindex_embeddings.py`、`.env`（`EMBEDDING_PROVIDER=local_onnx`、`EMBEDDING_MODEL_PATH=D:/models/bge-m3`）、`deploy/docker-compose.yml`（只读挂载模型目录） | `test_models_schema.py`、`test_analyst_utils.py`（协议/维度/代理）、`test_analyst_db.py`（写入 1024 维并最近邻查询）；2026-12-16 本地 ONNX 实测：`smoke_llm.py --skip-llm` `dim=1024`（冷启动 3.9s）、中英文相关句余弦 0.656 / 无关 0.316、`reindex_embeddings.py --all` 重算 32 chunks（12.7s）、中文查询 Top1 命中 Beyond Recall（0.5922）、评估 Recall@5 100% | 一期 | ✅ | 本地 ONNX（ONNX Runtime CPU + tokenizers）与 HTTP 服务两种接入均可用；切换模型/路径后执行 `scripts/reindex_embeddings.py` 重算向量即可 |
| NFR-OBS-01 | Langfuse 负责 Trace、Token、成本与评估 | 技术栈 / 评估与质量 | §6.8、§6.9、Q8 | `app/core/observability.py`（SDK 封装、no-op 降级、trace_scope/LLM 自动 generation）、`app/core/llm.py`、`app/services/runs.py`（根 trace + `agent_runs.langfuse_trace_id`）、`app/api/v1/search.py`、`app/api/v1/reviews.py`（score 回写）、`.env`（US cloud 凭据，不入库） | `test_observability.py`（8 用例）；真实上报：Langfuse `GET /api/public/v2/observations` 查到 run:88~91 的 `run:{id}:qa/report`、`orchestrator.plan`、`search.hybrid`、`qa.answer`（usage 763 tokens）、`qa.response`、`report.generate_report`、`reviewer.*`、`runtime.human_review_interrupt` 及 `collector.crawl_source` | 一期 | 🟡 | Trace / Token / 人工评分回写（T-20）已接入并实测；二期已补齐 T-12~T-14、T-17；`cost_usd` 仍为 0（未配置模型单价表，TD-09）；generation `modelId` 未持久化 |
| NFR-OBS-02 | 关键节点轨迹埋点：先列出符合 Langfuse 评估的轨迹位置信息进行人工审核，符合条件后并入项目规范 | 项目约束（2026-12-14 新增） | §6.9、`docs/langfuse-trace-points.md`、Q19 | `docs/langfuse-trace-points.md`（T-01~T-24、命名约定、评估对接映射、审核结论）、`DEVELOPMENT_PLAN.md` §6.9（v0.4） | 审核结论：Q19 用户确认全部采纳（2026-12-14） | 阶段 0（流程） | ✅ | 清单已审核通过并并入规范；必填 17 项、建议 6 项、可选 1 项 |
| NFR-OBS-03 | 轨迹埋点实施：按已批准的 T-01~T-24 在对应里程碑落地 trace/span/generation/event/score，并满足验收项（必填 17 项落地、`agent_steps` 与 generation 可互定位、`langfuse_trace_id` 非空、token/成本口径一致） | 项目约束 / Q19 | §6.9、`docs/langfuse-trace-points.md`、§15 | `app/core/observability.py`、`app/runtime/loop.py`、`app/graph/builder.py`、`app/core/llm.py`、`app/collectors/service.py`、`app/agents/{analyst,knowledge,trend,reviewer,report}.py`、`app/services/search.py`、`app/api/v1/{search,reviews}.py`、`scripts/smoke_langfuse.py` | `test_observability.py`；真实上报核验（run 88~91 + collector.crawl_source）；T-12/13/14（`knowledge.event_cluster`/`knowledge.topic_assign`/`knowledge.write_item`）与 T-17（`trend.explain` generation，真实强模型验证）已接入 | 二期 | 🟡 | 必填 17 项（T-01~T-06、T-08~T-10、T-12~T-15、T-17~T-20）已全部落地；建议级 T-07、T-11 已落地，T-16（趋势指标计算与信号检测）尚无独立 span，T-21~T-23 按需；可选 T-24 按需；`cost_usd` 与 generation `modelId` 仍待完善（TD-09） |
| NFR-QUAL-01 | 评估集 `eval_cases`/`eval_results`；每次更换模型或提示词必须跑回归 | 评估与质量 | §12.1、§13 | `scripts/eval_regression.py`（qa/summary/classification/entity_extraction/dedup/importance_rank 六类 + `--seed`/`--judge`/`--compare`）、`app/services/evaluation.py`、`eval_cases`/`eval_results` | 实测（2026-12-16）：qa Recall@5=100%、summary 可定位 100% + 忠实度 91.9%、classification 77.8%/macro-F1 0.698、entity 落地率 92.7%/关系合法率 100%、dedup 20 负例全对、importance_rank NDCG@10 0.9176；`--compare` 输出批次回退标记；`test_evaluation.py` 10 用例 | 二期 | 🟡 | 六类用例与回归脚本可用；样本量受现有 9 篇文章限制、标注为产出基线（非人工金标）、CI 门禁未接入；实库 `eval_cases` 64 / `eval_results` 146（2026-12-16 实库核对） |
| NFR-QUAL-02 | 在线质量：`reviews` 记录事实校验、引用核查、去重校验与人工抽检 | 评估与质量 | §6.2.7、§12.2、Q17 | `app/agents/reviewer.py`（规则通道 + `review_report_facts` LLM 逐句核查）、`app/api/v1/reviews.py`（human） | `test_phase1_db.py`（Review 落库/状态流转）、`test_report_insights.py`（LLM 核查抽样）、前端审核台浏览器验证 | 一期起 | ✅ | 规则（引用/证据/去重）、LLM 语义事实核查与人工抽检通道均已落地（见 FR-QA-01）；LLM 不可用时记录 skipped 不阻断 |
| NFR-QUAL-03 | 成功指标达成：摘要忠实度 ≥95%、分类准确率 ≥90%、实体 F1 ≥85%、聚类纯度 ≥90%、排序 Spearman ≥0.7、问答引用正确率 ≥95%、检索 Recall@10 ≥85%、每日处理量、单篇成本、采集成功率 ≥98%、P95 延迟 ≤15 分钟 | 评估与质量 / 待补充 8 | §12.3、Q9 | — | — | 一期起持续 | ⬜ | 目标值已确认（Q9）；待系统上线后度量与校准 |
| NFR-SEC-01 | 认证、多用户与角色权限（admin/editor/viewer，JWT，不开放注册） | 待补充 6 / Q6 | §9、§7.7 | `schema.sql`、`models.py`（`users.password_hash/is_active`，S9）、`config.py`（`jwt_*`） | `test_models_schema.py` | 一期 | 🟡 | 表字段与配置就绪；登录接口、密码哈希、RBAC 依赖未实现 |
| NFR-SEC-02 | 环境配置与密钥管理：密钥通过环境变量注入，不入库仓库 | 待补充 7 / 技术栈 | §14.2、Q2、Q11 | `.env.example`、`app/core/config.py`、`.gitignore`（忽略 `.env`） | 人工检查 | 阶段 0 | 🟡 | 本地模板就绪；生产 secrets 注入方案待部署环境确定后实施 |
| NFR-DEP-01 | Docker Compose 部署方案（postgres/pgvector、redis、minio、api、worker、beat、frontend） | 待补充 7 / Q11 | §14.1、§14.3 | `deploy/docker-compose.yml`、`deploy/Dockerfile.backend`、`deploy/Dockerfile.frontend`、`.env.example`、`.dockerignore` | `docker compose config --quiet` 通过；backend 镜像构建成功；postgres/redis/minio healthy、minio-init 建私有桶、api `/healthz`+`/readyz` OK、worker-orchestration/worker-collect/beat 运行中 | 阶段 0 | 🟡 | 后端全部服务实测运行；MinIO 官方镜像拉取被拒，改用 `pgsty/minio:RELEASE.2026-06-18T00-00-00Z`；frontend 容器在 `frontend` profile 下，因 `node:20-alpine` 拉取超时未实测构建；本地 PG 使用 trust 无密码认证；2026-12-16 已按新配置重建后端镜像并重启（只读挂载 `D:/models/bge-m3`，容器内 embedding `dim=1024`、`/readyz` ok） |
| NFR-REL-01 | 信源地址上线前逐个验证脚本与页面结构变化的告警 | 待补充 9 / sources.md §九 | §11.2、§11.3 | `backend/scripts/source_healthcheck.py`（四态结论、JSON 报告）、`config.py`（`robots_cache_hours` 等） | 2026-12-14 全量 15 源最终重跑：14 ok / 1 degraded（机器之心，JS 壳页）/ 0 blocked / 0 broken，报告 `docs/source-health-report.json`（GitHub Releases 以 `GITHUB_TOKEN` 认证通过） | 阶段 0 / 一期 | 🟡 | 脚本与全量验证完成（含 robots 通配符与 `github_api` 检查）；定时健康检查与页面结构变化告警（连续 2 次同因）未实现 |
| NFR-PERF-01 | 性能目标：流水线端到端延迟 P95 ≤ 15 分钟等 | 待补充 8 / Q9 | §12.3 | — | — | 一期起 | ⬜ | 无埋点与压测数据 |
| NFR-TEST-01 | 测试策略：信源解析单元测试（每个信源配验收样本）、流水线集成测试、Agent 端到端回归 | 评估与质量 | §13 | `backend/tests/unit/`（22 个测试文件、168 个用例）、`backend/tests/integration/`（collector/analyst/phase1/phase2/phase3 共 13 个集成用例）、`scripts/{smoke_analyst,eval_regression}.py`、`.github/workflows/ci.yml` | `pytest -q`：181 passed（含 13 DB）；`ruff check` 通过；前端 typecheck/build 通过 | 阶段 0 起持续 | 🟡 | 订阅/通知/知识/趋势/评估均有单测与 DB 集成；每信源验收样本与自动化真实 LLM E2E（纳入 CI）未建立 |
| NFR-GOV-01 | 项目执行依据计划文档；需要额外信息先人工审核，不得自行编造 | 项目约束 | `docs/IMPLEMENTATION-PLAN.md` §3、`docs/review-decisions.md` | `docs/review-decisions.md`（Q1~Q20）、`docs/REQUIREMENT_TRACEABILITY_MATRIX.md`、`DEVELOPMENT_PLAN.md`（v0.5） | 文档评审 | 全程 | ✅ | 决议记录、需求追踪矩阵与计划同步机制已建立 |

---

## 3. 数据层（DATA）

| 需求ID | 需求描述 | 来源 | 计划出处 | 实现位置 | 验证 / 测试 | 阶段 | 状态 | 备注 |
|---|---|---|---|---|---|---|---|---|
| DATA-01 | 核心数据模型 27 张表建表脚本（信源采集、内容、知识图谱、趋势、知识沉淀、产出订阅、运行质量） | 数据模型 | §5、`schema.sql` | `schema.sql` | `test_models_schema.py`；Docker `pgvector/pgvector:pg16` 实库校验 27 张业务表；LangGraph PostgresSaver 自动创建 4 张检查点表（`checkpoints`、`checkpoint_blobs`、`checkpoint_writes`、`checkpoint_migrations`），当前库共 32 张表 | 阶段 0 | ✅ | 检查点表由 `saver.setup()` 幂等创建，不在 `schema.sql`/Alembic 基线中管理 |
| DATA-02 | 评审增补 S1~S10 合入（订阅 source_id、待证实标记、公式/检测器版本、实体指标补齐、max_steps、prompt_version/embedding_model、用户认证字段、通知投递字段） | 项目约束 / Q4 | §5、`docs/review-decisions.md` | `schema.sql`、`app/db/models.py` | `test_models_schema.py`（`test_reviewed_schema_additions_present`、`test_schema_sql_contains_same_additions`） | 阶段 0 | ✅ | S7（jieba 分词）、S8（快照降级）为应用层约定，无 schema 变更 |
| DATA-03 | SQLAlchemy 模型与 `schema.sql` 一致，向量字段统一 `Vector(1024)` | 技术栈 / Q3 | §3、§4 | `app/db/base.py`、`app/db/models.py`、`app/db/session.py` | `test_models_schema.py`（DDL 编译、27 表、vector(1024)） | 阶段 0 | ✅ | 索引未在 ORM 模型中声明（以 `schema.sql` 为准） |
| DATA-04 | 数据库初始化与迁移基线（`init_db.py` / Alembic） | 待补充 7 | §14.3、`docs/IMPLEMENTATION-PLAN.md` §1 | `backend/scripts/init_db.py`、`backend/alembic.ini`、`backend/alembic/env.py`、`backend/alembic/versions/0001_baseline.py` | `init_db.py` 实库执行成功（27 表）；Alembic 基线在全新测试库 `upgrade head` 后与主库逐项一致（27 表 / 62 索引 / 3 HNSW / 37 CHECK / 48 FK），`downgrade base → upgrade head` 通过；主库 `stamp head` 后 `alembic_version=0001_baseline` | 阶段 0 | ✅ | 基线直接执行 `schema.sql`；后续结构变更新增版本文件；在 Docker 镜像运行时使用 `alembic` 时需在容器内指定 `DATABASE_URL` |

---

## 4. 阶段 0 工程项（DEV）

| 需求ID | 工作项 | 计划出处 | 实现位置 | 验证 / 测试 | 状态 | 备注 |
|---|---|---|---|---|---|---|
| DEV-01 | 人工评审 Q1~Q18 并记录决议 | `docs/IMPLEMENTATION-PLAN.md` §1、§3 | `docs/review-decisions.md` | 文档评审 | ✅ | Q1~Q18 按建议默认值；Q19 全部采纳（2026-12-14）；Q20 改用 GitHub API（2026-12-14） |
| DEV-02 | 仓库骨架、依赖管理与集中配置 | §3、§4、`docs/IMPLEMENTATION-PLAN.md` §1 | `backend/pyproject.toml`、`backend/app/core/config.py`、`.env.example`、`.gitignore` | 本地 venv 安装成功；`pytest` 导入通过 | ✅ | 仅后端骨架；前端脚手架未建 |
| DEV-03 | Docker Compose 与后端镜像模板 | §14.1 | `deploy/docker-compose.yml`、`deploy/Dockerfile.backend`、`deploy/Dockerfile.frontend`、`.dockerignore` | `docker compose config --quiet` 通过；`ai-radar-api:latest` 构建成功；postgres/redis/minio healthy、minio-init 建桶退出 0、api `/healthz` 与 `/readyz` OK、worker-orchestration/worker-collect/beat 运行中 | ✅ | 后端服务全部实测；frontend 服务在 `frontend` profile 下未构建（node 镜像拉取超时）；MinIO 改用 `pgsty/minio` 镜像 |
| DEV-04 | 信源健康检查脚本（robots、RSS/HTML/API 探测、元数据覆盖率、JSON 报告） | §11.3、`docs/IMPLEMENTATION-PLAN.md` §1 | `backend/scripts/source_healthcheck.py` | 2026-12-14 全量 15 源最终重跑：14 ok / 1 degraded（机器之心）/ 0 blocked / 0 broken；`test_robots_rules.py` 4 用例、`test_github_api_check.py` 6 用例 | ✅ | 已修复 robots 通配符匹配（`*`/`$`）并按实际 API 路径判定；新增 `_check_github_api`（Q20，支持 `GITHUB_TOKEN`、限流识别与提示、网络抖动重试 1 次）；报告 `docs/source-health-report.json` |
| DEV-05 | 15 个一期信源种子脚本（默认停用，可按健康报告启用） | §11.1、§14.3 | `backend/scripts/seed_sources.py` | `--dry-run` 输出 15 条；`--enable-from-report` 写入 PG `sources` 表 15 行（**15 个全部启用**）；`--update-existing` 更新 `github_releases` 为 `fetch_method=github_api` 及 API 配置 | ✅ | 已对真实库写入/更新验证；`--enable-from-report` 对部分报告未包含的信源保持原启停状态 |
| DEV-06 | LLM / Embedding 连通性冒烟测试 | §14.3、`docs/IMPLEMENTATION-PLAN.md` §1 | `backend/scripts/smoke_llm.py`、`backend/tests/unit/test_smoke_llm.py` | 7 个单测通过；实测（2026-12-14）：**4/4 ok**——small / medium / strong 均为 DeepSeek `deepseek-flash`（`https://api.deepseek.com`，回复 `pong`，约 340~440ms），embedding 为本机 Ollama `bge-m3`（`openai_compatible`，`http://localhost:11434/v1`，`dim=1024`，冷启动约 16s、热调用 19~40ms）；api 容器内经 `http://host.docker.internal:11434/v1` 冒烟 `dim=1024` 通过；`/readyz` 显示 `llm_configured` 三档 true | ✅ | 脚本新增 `--skip-llm`；**2026-12-16 起 Embedding 改为本地 ONNX 模型目录**（`EMBEDDING_PROVIDER=local_onnx`、`EMBEDDING_MODEL_PATH=D:/models/bge-m3`，容器经 compose 只读挂载 `/models/bge-m3`），`smoke_llm.py --skip-llm` 实测 `dim=1024`（冷启动约 3.9s），不再依赖 Ollama；三档 LLM 当前共用同一模型 `deepseek-flash`（可按成本再区分强/弱档） |
| DEV-07 | Next.js 前端脚手架 | §3、§10 | `frontend/package.json`、`frontend/src/app/*`、`frontend/src/components/*`、`frontend/src/lib/*` | `npx tsc --noEmit` 通过；`npm run build` 通过（13 条路由：首页 + 10 个业务占位页 + 动态文章详情 + not-found） | ✅ | Next.js 15 + React 19 + Ant Design 5 + ECharts + TanStack Query；页面业务功能已随各期实现（FR-FE-01~10 均 ✅，共 14 条路由）；Docker 镜像未构建（node 镜像拉取超时） |
| DEV-08 | CI 流水线（lint + 测试 + 前端构建 + compose 校验） | §13 | `.github/workflows/ci.yml` | YAML 解析通过，4 个 job：`backend`（ruff + 单元 168 例）、`backend-db`（pgvector/pgvector:pg16 服务 + `schema.sql` 初始化 + 全量 181 例）、`frontend`（tsc + next build）、`compose-config`（默认与 frontend profile 校验）；2026-12-16 本地等价命令全部通过（ruff、`pytest -q -m "not db"` 168 passed、`pytest -q` 含 DB 181 passed、`tsc`+`next build`、`compose config`） | 🟡 | 远端仓库已配置（`origin` = `https://github.com/userdodo3708/AI_news.git`）；工作流待提交推送后在 GitHub Actions 首次实跑验证 |

---

## 5. 增量更新记录

> 每次开发任务完成后在此追加一行，并同步更新对应需求行与「进度总览」。

| 日期 | 版本 | 变更内容 | 涉及需求ID |
|---|---|---|---|
| 2026-12-14 | v1.0 | 初版建立：定义 FR/NFR/DATA/DEV 编号体系与状态图例；录入阶段 0 已交付项（schema 增补 S1~S10、ORM 模型、配置、评分/热度/URL 模块、健康检查与种子脚本、Compose 模板、33 个单测）；登记 NFR-OBS-02（Langfuse 轨迹埋点清单）为待人工审核 | 全部；新增 NFR-OBS-02 |
| 2026-12-14 | v1.1 | Q19 审核通过（全部采纳 T-01~T-24，并入 `DEVELOPMENT_PLAN.md` §6.9 v0.4）：NFR-OBS-02 ⏸ → ✅；更新 NFR-OBS-01 备注；新增 NFR-OBS-03（轨迹埋点实施，⬜）；总数 94 → 95（✅ 9 / 🟡 33 / ⬜ 53 / ⏸ 0） | NFR-OBS-01、NFR-OBS-02、NFR-OBS-03、DEV-01 |
| 2026-12-14 | v1.2 | Docker Desktop 启动；PG 改为 trust 无密码并将数据持久化在 Docker 卷 `ai-radar_pgdata`；`init_db.py` 实库执行成功（27 表、vector/pg_trgm、5 向量列、3 HNSW）；全量 15 源健康检查完成（13 ok / 1 degraded / 1 blocked / 0 broken），修复 robots 通配符解析并新增 4 个单测（共 37 个）；种子写入 PG 15 行（14 启用）；DEV-04 🟡 → ✅，总数 95（✅ 10 / 🟡 32 / ⬜ 53 / ⏸ 0） | DATA-01、DATA-04、DEV-03、DEV-04、DEV-05、NFR-DEP-01、NFR-REL-01、NFR-COMP-01、NFR-COMP-02、FR-COL-01、FR-COL-04、NFR-TEST-01 |
| 2026-12-14 | v1.3 | Q20：GitHub Releases 由 `releases.atom` 改为 GitHub REST API（`fetch_method=github_api`，`GITHUB_TOKEN` 配置项）；健康检查新增 `_check_github_api` 与 5 个单测（共 42 个）；全量 15 源重跑为 13 ok / 1 degraded / 1 broken（GitHub API 匿名配额用尽，重置后或配 Token 可复验）；`seed_sources.py --update-existing` 更新 PG 中该信源记录（15 行，14 启用）；状态计数不变（95：✅ 10 / 🟡 32 / ⬜ 53 / ⏸ 0） | FR-COL-01、FR-COL-04、NFR-REL-01、NFR-COMP-02、DEV-04、DEV-05、NFR-TEST-01 |
| 2026-12-14 | v1.4 | 本地 `.env` 配置 `GITHUB_TOKEN` 后复验：GitHub Releases 状态 ok（认证配额 5000/小时，langchain 与 langgraph 各 5 条、覆盖率 100%）；全量 15 源最终 14 ok / 1 degraded / 0 blocked / 0 broken；`sources` 表 15/15 启用；GitHub API 检查增加连接重置重试 1 次（+1 单测，共 43 个）；`--enable-from-report` 支持部分报告不误停其他信源；状态计数不变（95：✅ 10 / 🟡 32 / ⬜ 53 / ⏸ 0） | FR-COL-01、NFR-REL-01、NFR-COMP-02、DEV-04、DEV-05、NFR-TEST-01 |
| 2026-12-14 | v1.5 | 阶段 0 收尾：DATA-04 🟡 → ✅（Alembic 基线 `0001_baseline`，新库实测一致并完成降级/升级循环，主库 stamp）；DEV-06 ⬜ → 🟡（`smoke_llm.py` + 7 单测，4 项待密钥实测）；DEV-07 ⬜ → ✅（Next.js 脚手架，tsc 与 build 通过，13 路由）；DEV-08 ⬜ → 🟡（CI 工作流已建、YAML 校验通过，未在托管平台运行）；更新 DEV-03、NFR-DEP-01、NFR-TEST-01（8 文件 50 用例）；后端全部容器（api/worker/beat/redis/minio）构建启动验证；总数 95（✅ 12 / 🟡 33 / ⬜ 50 / ⏸ 0） | DATA-04、DEV-03、DEV-06、DEV-07、DEV-08、NFR-DEP-01、NFR-TEST-01 |
| 2026-12-14 | v1.6 | LLM/Embedding 冒烟实测 4/4 通过：`.env` 补齐 `LLM_SMALL_API_KEY`，Embedding 改为本机 Ollama `bge-m3`（`EMBEDDING_PROVIDER=openai_compatible`、`EMBEDDING_BASE_URL=http://localhost:11434/v1`、1024 维）；compose 为 api/worker/beat 覆盖容器内地址 `http://host.docker.internal:11434/v1` 并加 `extra_hosts`；`smoke_llm.py` 新增 `--skip-llm`；重建镜像并重启后端服务，`/readyz` 显示 LLM 三档已配置、容器内 Embedding 冒烟通过；DEV-06 🟡 → ✅，总数 95（✅ 13 / 🟡 32 / ⬜ 50 / ⏸ 0） | DEV-06、NFR-MODEL-01 |
| 2026-12-14 | v1.7 | 用户更新 `.env`（补齐 `EMBEDDING_API_KEY`，新增空值 `EMBEDDING_BASE_URL_DOCKER`）后复测：宿主机冒烟仍 4/4 通过（small 664ms / medium 370ms / strong 297ms / embedding 188ms，dim=1024）；后端容器按新 `.env` 重建，`/readyz` 显示 database/redis ok、LLM 三档已配置，容器内 Embedding 冒烟通过（211ms，dim=1024）；状态计数不变（95：✅ 13 / 🟡 32 / ⬜ 50 / ⏸ 0） | DEV-06、NFR-MODEL-01 |
| 2026-12-14 | v2.0 | 进入一期（Runtime/Orchestrator + Collector）：新增 `app/core/llm.py`、`app/runtime/*`、`app/agents/*`、`app/graph/*`、`app/collectors/*`、`app/pipeline/dedup.py`、`app/core/storage.py`、`app/services/{runs,alerts}.py`、`app/api/v1/runs.py`、`app/workers/tasks/*`；FR-COL-01/02/04/05/06、NFR-ARC-05、FR-API-01 → ✅；FR-RUN-01/02/03、NFR-ARC-01/02/04 → 🟡；更新 FR-COL-03、NFR-ARC-03、NFR-COST-03、NFR-TEST-01（99 单元 + 5 DB 集成）、DATA-01（+4 检查点表）；实测 API run 5 succeeded（2 条 raw_documents + MinIO 快照）、到期派发 14 源全部 success（485 文档 / 18 重复 / 389 快照），修复 NUL 字符入库问题；总数 95（✅ 20 / 🟡 33 / ⬜ 42 / ⏸ 0） | FR-COL-01~06、FR-RUN-01~03、FR-API-01、NFR-ARC-01~05、NFR-COST-03、NFR-TEST-01、DATA-01 |
| 2026-12-15 | v2.1 | Analyst 分析流水线完成：新增 `app/core/embeddings.py`、`app/core/http.py`、`app/pipeline/{chunking,tokenizer,evidence}.py`、`app/prompts/analyst.py`、`app/agents/analyst.py`、`app/workers/tasks/analyze.py`、`scripts/smoke_analyst.py`；`Vector(1024)` 类型读写；接入 Registry/Orchestrator（analyze 模板）/Celery analyze；FR-ANA-01~04、FR-COL-03、NFR-COST-01/02 → ✅；FR-KB-01/06、FR-RUN-01/02、NFR-TRACE-02、NFR-COMP-01、NFR-MODEL-01、NFR-TEST-01 → 更新；真实模型（DeepSeek `deepseek-flash` + Ollama `bge-m3`）分析 4 篇全部入库（run 29，34.5s / 11,348 tokens），关键词与向量检索均命中（向量最近邻第 1，0.8024）；110 单元 + 6 DB 集成测试通过；总数 95（✅ 27 / 🟡 31 / ⬜ 37 / ⏸ 0） | FR-ANA-01~05、FR-COL-03、FR-KB-01/06、FR-RUN-01/02、NFR-TRACE-02、NFR-COST-01~03、NFR-COMP-01、NFR-MODEL-01、NFR-TEST-01 |
| 2026-12-15 | v2.2 | 文档拆分与进度体系：`DEVELOPMENT_PLAN.md` 第 15~17 章迁至 `docs/IMPLEMENTATION-PLAN.md`（里程碑/风险/审核清单）；新增 `PROGRESS.md`（进度与实测）与 `TECHNICAL-DEBT.md`（技术债/风险/补全计划）；本矩阵中 §15~§17 引用改为指向新文档；需求状态与计数不变（95：✅ 27 / 🟡 31 / ⬜ 37） | NFR-GOV-01、DEV-01/02/04/06、FR-COL-06、NFR-OBS-03 |
| 2026-12-15 | v2.3 | 阶段 1 W4~W5：新增 `app/services/search.py`（RRF + tsquery OR + 按文章去重）、`app/agents/{report,reviewer}.py`、`app/api/v1/{articles,sources,reports,reviews,search}.py`、`app/workers/tasks/report.py`（Beat 07:30）、`scripts/eval_regression.py`；Orchestrator report/qa/composite 计划更新；前端资讯流/详情/检索问答/报告/信源/运行/审核页面；FR-API-02/03、FR-RPT-02/04、FR-QA-02/03/04、FR-FE-01/02/03/06/08/09/10、FR-KB-06、NFR-COMP-01 → ✅；FR-API-06/07、FR-RPT-03、FR-QA-01、NFR-QUAL-01 → 🟡；实测报告 run 61（9 篇/9 引用/Reviewer pass/waiting_review）、问答 run 60（真实 LLM 引用）、前端浏览器验证、评估 Recall@5 100%；120 单元 + 7 DB 测试；总数 95（✅ 43 / 🟡 35 / ⬜ 17 / ⏸ 0） | FR-API-02/03/06/07、FR-RPT-02/03/04、FR-QA-01~04、FR-FE-01/02/03/06/08/09/10、FR-KB-06、NFR-COMP-01、NFR-QUAL-01/02、NFR-TEST-01 |
| 2026-12-15 | v2.4 | 开发进度对齐核对（不改需求状态）：单元 120 passed、DB 集成 7 passed、ruff 通过、前端 tsc + build 通过（13 条路由）；RTM 逐行计数与总览一致（95：✅ 43 / 🟡 35 / ⬜ 17 / ⏸ 0）；DB 计数刷新（raw_documents 591、articles 9、chunks 32、entities 45、article_entities 47、relations 26、eval_cases/results 9/9）；发现并登记 reports/report_citations/reviews 当前为空（TD-D19，FR-RPT-02 备注）；文档 Q20 引用对齐 | FR-RPT-02、DEV-01、NFR-TEST-01 |
| 2026-12-15 | v2.5 | 重新生成日报验证：`POST /api/v1/reports` → run 81 `waiting_review`；`reports` 1（id 8，daily 2026-12-15，reviewing）/ `report_citations` 9 / `reviews` 2（pass）；`/reports` 返回 1 条、`/reviews/pending` reports=1/articles=6；TD-D19 关闭；状态计数不变（95：✅ 43 / 🟡 35 / ⬜ 17 / ⏸ 0） | FR-RPT-02、TD-D19 |
| 2026-12-16 | v2.8 | **评估集 v1 五类任务落地**：新增 `app/services/evaluation.py`（classification accuracy/macro-F1、entity micro P/R/F1、dedup P/R（无正例记 None）、证据可定位率、余弦相似度、not_found_rate）与 `tests/unit/test_evaluation.py`（10 用例，单元测试 138）；`scripts/eval_regression.py` 支持 `--task qa|summary|classification|entity_extraction|dedup|all`、`--seed`、`--judge`（summary 忠实度 / classification 重跑，真实 LLM）；实库 seed 53 条用例、`eval_results` 145 条；实测 qa Recall@5=100%、summary 可定位 100% + 忠实度 91.9%、classification accuracy 77.8%/macro-F1 0.698、entity 落地率 92.7%/关系合法率 100%、dedup 20 负例全对；NFR-QUAL-01、FR-ANA-05、NFR-TEST-01 更新；状态计数不变（95：✅ 44 / 🟡 35 / ⬜ 16）；一期期终评审记录见 `IMPLEMENTATION-PLAN.md` §1.6 | NFR-QUAL-01、FR-ANA-05、NFR-TEST-01 |
| 2026-12-16 | v3.0 | **阶段 2（二期）实现**：`app/agents/knowledge.py`（事件聚类/归并、canonical T1 优先、待证实、tag→topic、知识条目强制 citation、四状态、实体归一合并）、`app/agents/trend.py` + `app/services/trends.py` + `app/collectors/external.py` + 提示词（GitHub/HN 信号、`heat_v1` 指标 upsert、四类信号、强模型证据化解读）、`app/workers/tasks/{knowledge,trend,common}.py` 与 Beat、Orchestrator knowledge 意图与 composite 链路、周报趋势/知识章节、Reviewer LLM `fact_check`、`/knowledge` `/entities` `/topics` `/graph` `/trends/*` API、前端 `/trends` `/knowledge`、评估 importance_rank 与 `--compare`、T-12~T-14/T-17 埋点；FR-KB-01~05/07、FR-TRD-01~04、FR-QA-01、FR-API-04/05、FR-FE-05、FR-RUN-01/02、NFR-TRACE-03 → ✅；158 单元 + 10 DB 集成、ruff、前端 14 路由通过；总数 95（✅ 61 / 🟡 26 / ⬜ 8 / ⏸ 0） | FR-KB、FR-TRD、FR-QA-01、FR-API-04/05、FR-FE-05、FR-RUN-01/02、NFR-TRACE-03、NFR-QUAL-01、NFR-OBS-03、NFR-TEST-01 |
| 2026-12-16 | v3.1 | **阶段 3（三期）实现**：`app/services/subscriptions.py`（订阅校验/匹配/频率闸门/in_app·email·webhook 投递 + HMAC 签名 + 重试）、`app/api/v1/subscriptions.py`（订阅 CRUD、`/subscriptions/run`、通知列表与已读）、Beat 每 10 分钟匹配 / 每 2 分钟投递；前端 `/subscriptions`、`/notifications`、`/graph`（ECharts 力导向）、`/entities/[id]`；政策信源 3 个（EU AI Act / NIST / 网信办）健康 3/3 ok 并启用、各采集 2 条；`app/mcp/server.py` + `scripts/run_mcp_server.py`（5 个只读工具，selftest 通过）；`docs/DEPLOYMENT.md` 部署与运维手册；181 测试（168 单元 + 13 DB）、ruff、前端构建通过；FR-SUB-01/02、FR-API-06、FR-FE-04/07 → ✅，FR-SUB-03 → 🟡；总数 95（✅ 66 / 🟡 26 / ⬜ 3 / ⏸ 0） | FR-SUB-01~03、FR-API-06、FR-FE-04、FR-FE-07、NFR-TEST-01、NFR-DEP-01 |
| 2026-12-16 | v2.9 | **修复 TD-D20（推理模型空 content）**：`LLMClient._call_openai_compat` 在 `content` 为空且 `reasoning_content` 非空（`finish_reason=length`，推理吃满 `max_tokens`）时，自动将 `max_tokens` 放大为 `max(max_tokens*4, 1024)`（上限 8192）重试一次并按两次累计 token；仍为空抛 `LLMError`（附 `finish_reason`、reasoning 长度与建议）；`test_llm_client.py` 新增 3 用例（自动重试成功 / 两次仅推理报错 / 无推理空输出保持原行为），单元测试 138 → 141；真实 `deepseek-flash` 以 `max_tokens=16` 调用由必空变为返回 `{"category": "model"}`（tokens 206/62）；状态计数不变（95：✅ 44 / 🟡 35 / ⬜ 16） | NFR-COST-03、NFR-TEST-01、TD-D20 |
| 2026-12-16 | v2.7 | **Embedding 切换为本地 ModelScope ONNX**：`D:/models/bge-m3`（`onnx/model.onnx` 2.26GB + `tokenizer.json` + CLS pooling，hidden 1024）；`EmbeddingClient` 新增 `local_onnx`（ONNX Runtime CPU + tokenizers，`sentence_embedding`/CLS + L2 归一，`EMBEDDING_MAX_LENGTH`/`EMBEDDING_ONNX_THREADS` 可配）；`.env`/`.env.example` 同步、`pyproject.toml` 增 `embedding` extra、`Dockerfile.backend` 安装该 extra、compose 只读挂载模型目录；新增 `scripts/reindex_embeddings.py` 并执行 `--all` 重算 32 chunks（12.7s）；`smoke_llm.py --skip-llm` `dim=1024`（冷启动 3.9s）；中文查询 Top1 = article 28（0.5922）；NFR-MODEL-01 🟡 → ✅；128 单元 + 7 DB 测试、ruff、`compose config` 通过；总数 95（✅ 44 / 🟡 35 / ⬜ 16 / ⏸ 0） | NFR-MODEL-01、NFR-QUAL-01、NFR-OBS-03、DEV-06 |
| 2026-12-16 | v3.2 | **文档同步核对（不改实现，仅修正过期备注与计数）**：NFR-TRACE-01（事件归并已由 Knowledge Agent 实现）、NFR-TRACE-02（趋势/知识/报告引用校验均已强制）、NFR-COMP-02（robots/限速/UA/失败停用在 Collector 已实现）、NFR-QUAL-02（LLM 逐句 `fact_check` 已落地）🟡 → ✅；刷新 NFR-TRACE-04（指标写入已实现，系数仍为代码内默认值）、NFR-COST-03（趋势解读已用强模型，日报/周报仍模板化）、NFR-OBS-01（二期埋点已补）、NFR-OBS-03（修正 T-16 描述：T-16 为建议级趋势指标/信号检测、尚无独立 span；必填 17 项全部落地）、NFR-ARC-01、NFR-QUAL-01（实库核对 `eval_cases` 64 / `eval_results` 146）、FR-API-08、DEV-07 备注；总数 95：✅ 70 / 🟡 22 / ⬜ 3 / ⏸ 0 | NFR-TRACE-01/02/04、NFR-COMP-02、NFR-COST-03、NFR-OBS-01/03、NFR-ARC-01、NFR-QUAL-01/02、FR-API-08、DEV-07 |

## 6. 维护约定

1. **何时更新**：每完成一个开发任务（提交/合并）时同步更新本文件；只改状态变化的行与「进度总览」计数，不重写未变化的行。
2. **新增需求**：`CLAUDE.md` 新增约束/功能时，先在此登记新的需求ID（沿用 `FR-<模块>-NN` / `NFR-<类别>-NN` / `DATA-NN` / `DEV-NN`），同步修订 `DEVELOPMENT_PLAN.md`。
3. **实现位置**：填写相对仓库根目录的真实文件路径；文件不存在时不得填写。
4. **验证列**：填写实际执行过的测试文件或命令；仅有设计无实现时填 `—`。
5. **状态变更依据**：⬜ → 🟡 → ✅ 必须伴随可核对的产物（文件/测试）；⏸ 仅在人工审核完成（见 `docs/review-decisions.md`、`docs/langfuse-trace-points.md` 审核表）后变更。
6. **引用关系**：`docs/langfuse-trace-points.md` 中的关联需求ID（如 `FR-RUN-01`、`NFR-TRACE-02`、`NFR-COMP-01`）均以本矩阵为准；新增/改名需求ID时需同步检查该清单。
