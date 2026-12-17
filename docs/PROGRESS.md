# AI Radar 开发进度（PROGRESS）

> 最后更新：2026-12-17
> 说明：本文记录「已完成 / 进行中 / 下一步」与可核对的实测证据；需求级状态与代码映射以 `REQUIREMENT_TRACEABILITY_MATRIX.md` 为准，排期与审核清单见 `IMPLEMENTATION-PLAN.md`，遗留问题见 `TECHNICAL-DEBT.md`。
> 维护方式：每完成一个开发任务追加/更新对应条目，并在文末「更新记录」加一行；不在此重复设计细节。

## 1. 总体状态

| 阶段 | 状态 | 摘要 |
|---|---|---|
| 阶段 0：前置确认与工程地基 | ✅ 已完成（CI 实跑、前端容器构建 2 项受环境限制） | Q1~Q20 评审完成；27 张业务表 + Alembic 基线；15 个信源启用；Docker 后端服务运行；Next.js 脚手架构建通过；LLM/Embedding 冒烟 4/4 |
| 阶段 1：一期 MVP | ✅ 核心完成（上线前工程化余项见技术债） | Runtime、Orchestrator、LangGraph、Collector、Analyst、**混合检索与引用问答、日报/周报、Reviewer、业务 API、前端核心页面、评估集 v1** 已完成；Knowledge/Trend 属二期；**认证与 RBAC（JWT、/auth/*、/me、admin/editor/viewer）已于 2026-12-17 落地**（TD-08 关闭） |
| 阶段 2：二期 | ✅ 核心完成（余项见技术债） | **Knowledge Agent（事件聚类/主题/实体归一/知识四状态/待证实）、Trend Agent（外部信号/每日指标/四类信号/证据化解读）、周报趋势章节、Reviewer LLM 事实核查、单条资讯解读与重点推荐、知识库与趋势 API/前端、评估集 importance_rank 与批次对比、BERTopic/TF-IDF 候选话题发现与实体向量合并** 已完成 |
| 阶段 3：三期 | ✅ 核心完成（余项见技术债） | **订阅 CRUD/匹配/频率闸门与站内/邮件/Webhook 通知（HMAC + 重试）、通知中心与订阅管理页、实体/主题图谱页与实体详情、3 个政策信源接入与解析校准、MCP Server 5 个只读工具、部署与运维手册** 已完成；「重大变化→知识条目」定向触发仍为余项 |

需求追踪矩阵当前计数（95 行）：**✅ 76 / 🟡 18 / ⬜ 1 / ⏸ 0**（2026-12-17 v3.9：P1 质量基线三项落地，NFR-TEST-01 🟡 → ✅）。

## 2. 里程碑完成情况

| 里程碑 | 状态 | 完成时间 | 证据 |
|---|---|---|---|
| 数据模型、schema 增补 S1~S10、Alembic 基线 | ✅ | 2026-12-14 | 27 表 / 5 个 `vector(1024)` / 3 个 HNSW；新库 `upgrade head` 与 `schema.sql` 一致；主库已 stamp |
| 15 个一期信源健康检查与种子 | ✅ | 2026-12-14 | 14 ok / 1 degraded（机器之心 JS 壳页）/ 0 blocked / 0 broken；`sources` 15 条全部启用 |
| Docker Compose 后端与前端脚手架 | ✅ | 2026-12-14 | postgres/redis/minio healthy；api/worker-orchestration/worker-collect/beat 运行；前端 `tsc` + `next build` 通过 |
| LLM / Embedding 连通性 | ✅ | 2026-12-16 复测 | `smoke_llm.py` LLM 3/3 DeepSeek `deepseek-flash` + Embedding 本地 ONNX `bge-m3`（`D:/models/bge-m3`，1024 维，冷启动约 3.9s） |
| Runtime / Agent Loop / 工具权限 / 预算与步数 | ✅ | 2026-12-14 | `app/runtime/*`；`test_runtime_loop.py` |
| Orchestrator 意图识别与模板 DAG | ✅（模型回退已有） | 2026-12-14 | collect/analyze/trend/report/qa/track/composite 模板；`test_orchestrator.py` |
| LangGraph 编排、检查点、人工审核中断 | ✅（失败重跑为新线程） | 2026-12-14 | plan→execute→human_review→finalize；PostgresSaver；集成测试覆盖 approve/reject |
| Collector：RSS/HTML/GitHub API/signals-only、robots、限速、L1~L3、快照、失败停用 | ✅ | 2026-12-14 | 实测 run 5 + 到期派发 14 源 success；485 条 raw_documents / 18 重复 / 389 快照 |
| Celery 队列、Beat 调度、运行追踪 API + SSE | ✅ | 2026-12-14 | orchestration/collect 队列；`/api/v1/runs` 全套；SSE 实测 |
| **Analyst：粗筛→分析/证据校验/评分→分块向量化→L4→实体关系** | ✅ | 2026-12-15 | `app/agents/analyst.py`、`app/prompts/analyst.py`、`app/pipeline/{chunking,tokenizer,evidence}.py`；`test_analyst_utils.py`、`test_analyst_db.py` |
| Analyst 接入 Registry / Orchestrator / Celery analyze | ✅ | 2026-12-15 | run 17/23 由「分析待处理资讯，最多 3 条」生成 `analyst.analyze_batch` 并经 analyze 队列执行 |
| Vector 类型读写 + Embedding 客户端 + 对象存储下载 | ✅ | 2026-12-16 | `Vector(1024)` 双向读写；`local_onnx`（ONNX Runtime CPU，模型目录可配置）/ OpenAI 兼容 / TEI；本地地址绕代理；MinIO 快照读取；`scripts/reindex_embeddings.py` 重建向量索引 |
| 混合检索（关键词 + 向量 RRF）与 `/search` | ✅ | 2026-12-15 | `app/services/search.py`；tsquery OR + 停用词过滤 + 按文章去重；`test_phase1_utils.py`、`test_phase1_db.py` |
| 带引用问答 `/qa`（SSE 接口） | ✅ | 2026-12-15 | `app/agents/report.py`（qa）、`app/api/v1/search.py`；真实 LLM run 60 返回引用；当前 SSE 为整段 delta，非 token 级 |
| 日报/周报基础版 + 引用 | ✅ | 2026-12-15 | `app/agents/report.py`、`app/workers/tasks/report.py`（Beat 07:30）；run 61 生成 9 篇日报/9 引用并进入 `waiting_review` |
| Reviewer 规则校验与人工审核 | ✅ | 2026-12-15 | `app/agents/reviewer.py`、`app/api/v1/reviews.py`；引用/证据/去重检查，pending + 人工结论 |
| 业务 API（articles/sources/reports/reviews/search/qa） | ✅ | 2026-12-15 | `app/api/v1/*`；`test_phase1_db.py` 覆盖列表/详情/报告/待审核；CORS 已配置 |
| 前端核心页面 | ✅ | 2026-12-15 | 资讯流、文章详情、检索问答、报告列表/详情、信源、运行追踪、审核台；`tsc` + `next build` 通过（13 条路由），浏览器验证通过 |
| 评估集 v1（六类任务）与回归脚本 | ✅ | 2026-12-16 | `scripts/eval_regression.py` + `app/services/evaluation.py`：qa/summary/classification/entity_extraction/dedup/importance_rank；qa Recall@5=100%、summary 证据可定位 100% + LLM 忠实度 91.9%、classification accuracy 77.8%/macro-F1 0.698、entity 落地率 92.7%/关系合法率 100%、dedup 20 负例全对（无正例，P/R n/a）、importance_rank NDCG@10 0.9176；`--compare` 输出批次对比 |
| **Knowledge Agent：事件聚类/主题/实体归一/知识四状态** | ✅ | 2026-12-16 | `app/agents/knowledge.py` + `app/prompts/knowledge.py`：余弦 0.85 + 标题/实体重叠归并、T1 优先 canonical、待证实判定、tag→topic、知识条目 + 强制 citation、superseded/disputed/outdated、实体归一化合并；`test_knowledge_utils.py`、`test_phase2_db.py` |
| **Trend Agent：外部信号/每日指标/四类信号/证据化解读** | ✅（BERTopic 待补） | 2026-12-16 | `app/agents/trend.py`、`app/services/trends.py`、`app/collectors/external.py`、`app/prompts/trend.py`：GitHub stars/forks + HN 点数/评论、`heat_v1` 指标 upsert、emerging/surging/declining/co_occurrence、强模型解读（校验 [article_id] 证据）；`test_trend_utils.py`、`test_phase2_db.py` |
| 周报趋势/知识章节 + Reviewer LLM fact_check + 发布流程 | ✅ | 2026-12-16 | `render_report` 周报追加趋势信号与知识沉淀（[article_id] 改写为报告引用号）；`review_report_facts` 逐句核查；Orchestrator 报告模板默认带 `fact_check`；发布接口沿用 |
| **FR-RPT-01 单条资讯解读与重点推荐** | ✅ | 2026-12-16 | `app/agents/report.py`（`interpret_article`）、`app/prompts/report.py`、`app/services/interpretation.py`、`app/services/recommendations.py`；API `GET /api/v1/articles/recommended`、`GET/POST /api/v1/articles/{id}/interpretation\|interpret`；前端资讯流「重点推荐」+ 文章详情「单条解读」卡片；`test_interpretation.py` 8 例 + `test_phase1_db.py` 新集成用例；全量 197 passed（183 单元 + 14 DB） |
| 知识库/实体/主题/图谱/趋势 API | ✅ | 2026-12-16 | `/knowledge`、`/entities`、`/entities/{id}/relations`、`/topics`、`/graph`、`/trends/overview`、`/trends/signals`、`/trends/metrics/{topics,entities}`；OpenAPI 35 路径 |
| 前端趋势看板与知识库页 | ✅ | 2026-12-16 | `/trends`（概览 + ECharts 热度曲线 + 信号表）、`/knowledge`（筛选 + 详情抽屉 + 引用）；`tsc` + `next build` 14 条路由通过 |
| Langfuse 观测埋点（TD-09） | 🟡 部分完成（2026-12-17 成本口径落地） | `app/core/observability.py` 接入 langfuse SDK；`agent_runs.langfuse_trace_id` 非空；已实现 T-01~T-11、T-12~T-15、T-17~T-20；T-17 趋势解读 generation 已用真实强模型验证 `[article_id]` 引用约束；**2026-12-17 新增模型单价表与 `cost_usd`**（`/meta/pricing`、Langfuse `cost_details`、`agent_runs.cost_usd` 归集）；T-16 独立 span 与 T-21~T-24 仍按需 |
| **订阅匹配与通知投递** | ✅ | 2026-12-16 | `app/services/subscriptions.py`（topic/entity/source/keyword 匹配 + min_score + realtime/24h/7d 闸门 + `(subscription_id, article_id)` 去重）、`app/workers/tasks/subscriptions.py`、Beat `match-subscriptions`(600s)/`deliver-notifications`(120s)；`test_subscriptions_utils.py`、`test_phase3_db.py` |
| **订阅/通知 API 与前端页** | ✅ | 2026-12-16 | `/api/v1/subscriptions`（GET/POST/PATCH/DELETE/run）、`/api/v1/notifications`（GET + 批量已读）；前端 `/subscriptions`、`/notifications` |
| **图谱 API 与实体/主题图谱页** | ✅ | 2026-12-16 | `/api/v1/graph`（实体/主题、1~2 跳）、`/entities/{id}` 详情+关系+文章；前端 `/graph`（ECharts force）、`/entities/[id]` |
| **3 个政策信源接入** | ✅ | 2026-12-16 | `seed_sources.py` `POLICY_SOURCES`（EU AI Act / NIST / 国家网信办）+ `--include-policy`；健康检查 3/3 ok；DB 启用源 18 个（id 286/287/288） |
| **MCP Server（只读工具）** | ✅ | 2026-12-16 | `app/mcp/server.py` 五工具（search_articles / get_article / search_knowledge / get_trend_overview / list_sources）；`scripts/run_mcp_server.py` 支持 stdio/sse/streamable-http + `--selftest`；`test_mcp_server.py` |
| **部署与运维手册** | ✅ | 2026-12-16 | `docs/DEPLOYMENT.md`：环境要求、`.env` 分组、首次部署、调度表、监控告警、备份恢复、故障排查、升级与 MCP 接入 |
| **认证与 RBAC（NFR-SEC-01、FR-API-08）** | ✅ | 2026-12-17 | `app/core/security.py`（Argon2id 哈希、JWT access/refresh、`get_current_user`、`require_admin/editor/viewer`）、`app/api/v1/auth.py`（`/auth/login`、`/auth/refresh`、`/me`）、`app/services/users.py`、`scripts/{create_user,seed_users}.py`、`schema.sql` §12 + Alembic `0002_seed_default_users`；写接口/审核/发布/订阅通知 API 已保护（401/403）；前端 `/login` + token 自动刷新；`test_auth.py` 51 例，单元 234 passed、ruff、前端 build 16 路由 |
| **模型单价表与 cost_usd（TD-09）** | ✅ | 2026-12-17 | `app/services/pricing.py`（`pricing_v2`、分档输入/输出单价、`estimate_cost`/`cost_details`）、`LLMResponse.cost_usd`、Langfuse `cost_details` 上报、`/api/v1/meta/pricing`；单价按 DeepSeek `deepseek-flash` 官网峰值+缓存未命中价（输入 0.0003、输出 0.0012 USD/1K），成本为上限估算；Runtime/Analyst/Knowledge/Trend/Reviewer/Report/QA 记录点归集到 `agent_runs.cost_usd`；`test_pricing.py` 4 例 |
| **默认账号弱密码治理（TD-D26）** | ✅ | 2026-12-17 | `schema.sql` 与 Alembic `0002` 不再写死弱密码（生产跳过种子）；`seed_users.py`/`create_user.py` 支持 `--random` 与 `--allow-weak`；生产环境弱密码/纯数字/短密码直接拒绝；`security_checks` 与 `security_check.py` 核验默认账号 |
| **评估回归 CI 门禁（TD-10）** | ✅ | 2026-12-17 | `app/services/evaluation.regression_gate` + `eval_regression.py --compare --fail-on-regression --max-regression`（回退退出码 2）；CI `backend-db` 增加门禁 step（无批次自动跳过）；单测 3 例 |
| **生产 PG 认证与 secrets（TD-D12 / NFR-SEC-02）** | ✅ | 2026-12-17 | `deploy/docker-compose.prod.yml`（scram-sha-256 + 必填密码）、`.env.production.example`、`app/core/security_checks.py` + 启动拒绝不安全配置、`scripts/security_check.py`；基础/生产 compose `config` 通过，`test_security_checks.py` 7 例 |
| **CI 托管实跑（DEV-08 / TD-18）** | ✅ | 2026-12-17 | GitHub Actions run `50058138820`（commit `41c3561`）：backend（255 单元）、backend-db（14 DB 集成 + eval `--compare` 门禁）、frontend、compose-config 全部 success；可选 `llm-smoke` 按预期 skipped |
| **每信源验收样本与站点解析（TD-17 / TD-D07 / TD-D25）** | ✅ | 2026-12-17 | `backend/tests/fixtures/sources/` 18 源样本 + `test_source_fixtures.py`；`html_extract.py`（选择器/编码兜底/OG+JSON-LD/分页）、`render.py` + `fetch_playwright`（缺浏览器降级 HTTP）、`source_healthcheck.py` 结构指纹与 Playwright 分支 |
| **评估标注工具与扩量（TD-10）** | ✅（人工金标待人工复核） | 2026-12-17 | `eval_cases.label_source/labeled_by/labeled_at` + Alembic `0003`；`scripts/eval_labels.py` 导出/导入/`--promote`/统计；`eval_regression.py --seed-limit` 按信源轮转扩量、`--label-source auto` |
| **L4 多 chunk / 实体向量合并 / 候选话题与阈值校准（TD-D01 / D03 / D21）** | ✅ | 2026-12-17 | `pipeline.dedup.multi_chunk_similarity` + Analyst 多 chunk 判重审计；Knowledge 实体向量+LLM 合并（`external_ids.merges`）；`services/topic_discovery.py` + `knowledge.discover_topics` + Beat 02:30；`scripts/calibrate_thresholds.py` |

## 2.1 二期核心链路

| 环节 | 结果 |
|---|---|
| 事件聚类（真实库 9 篇） | 9 个事件：7 个 `corroborated`（有 T1/T2 一手来源）、2 个 `unverified`（仅 T3/T4）；`article_count/source_count` 与实际文章一致 |
| 主题归并 | 42 个 tag 主题（`origin=discovered`、`status=candidate`），45 条 `article_topics` |
| 知识沉淀 | 仅 `final_score ≥ 75` 的 1 篇生成 `fact` 知识条目，`knowledge_citations` 1 条（含 chunk 与 quote）；没有任何无引用条目 |
| 每日指标 | 2026-12-14~15：`topic_metrics_daily` 43 行、`entity_metrics_daily` 47 行，`heat_v1` 版本写入 |
| 趋势信号 | 当前真实库只有 1 天数据、每个主题 1 个事件，未达 emerging 阈值（≥3 事件），`trend_signals` = 0（符合预期）；集成测试用 3 事件样本验证 emerging 可产出且 evidence 非空 |
| 趋势解读 | 真实强模型生成示例：「agent-skills heat 12.5、events_7d 3…证据不足，不作判断」并带 `[14][16][21]`；tokens 655 |

## 2.2 三期核心链路（2026-12-16）

| 环节 | 结果 |
|---|---|
| 订阅匹配 | 四类目标（topic/entity/source/keyword）+ `min_score` + 频率闸门；集成测试第二轮匹配 `skipped_duplicate ≥ 1`（同一文章不重复推送） |
| 通知投递 | 站内 `sent`；Webhook 头 `X-AI-Radar-Signature: sha256=<hmac>` 与实际 body 一致；Webhook 返回 500 → `failed` 且 `attempt_count=1`；达 `NOTIFICATION_MAX_ATTEMPTS` 后跳过 |
| 政策信源 | 健康检查 3/3 ok（`docs/source-health-report-policy.json`）；DB 启用源 18 个（政策 id 286/287/288）；286/288 直采各 2 条 `success` |
| MCP 自检 | `run_mcp_server.py --selftest` 5/5 OK：`search_articles("agent memory",3)` 向量命中 article 28、`get_article(28)`、`search_knowledge` 返回知识 id 9、`get_trend_overview` 最新指标日 2026-12-15、`list_sources` total 18 |
| 图谱 | `/api/v1/graph` 与 `/entities/{id}` 返回实体/主题节点与关系；前端 `/graph`、`/entities/[id]` 构建通过 |

## 2.4 认证与 RBAC（2026-12-17）

| 环节 | 结果 |
|---|---|
| 密码与 token | Argon2id 哈希（`hash_password` / `verify_password`）；JWT access（默认 30 分钟）+ refresh（默认 7 天），claims 含 `sub/email/role/type/jti/iat/exp`，校验签名、过期、类型；refresh 轮换并重新校验用户 `is_active` |
| 认证接口 | `POST /api/v1/auth/login`（邮箱或裸账户名，如 `admin` 自动补全 `@ai-radar.local`；错误 401、停用 403）、`POST /api/v1/auth/refresh`（body 或 Bearer 传 refresh token）、`GET /api/v1/me`（需 access token） |
| 角色权限 | `admin`：全部（含 `PATCH /sources/{id}`）；`editor`（含 admin）：创建任务/取消恢复、生成报告/解读、触发采集、审核与发布、触发订阅匹配；`viewer`（任意登录用户）：查看、检索、问答、管理本人订阅与通知。未认证 401（`WWW-Authenticate: Bearer`），角色不足 403 |
| 数据归属 | 订阅/通知按当前用户隔离（非 admin 仅见本人，admin 可管理全部）；人工审核写 `reviews.reviewer_id`；用户触发的任务写 `agent_runs.user_id` |
| 默认账号 | `admin` / `123456`（admin）、`user001` / `123456`（viewer），邮箱 `@ai-radar.local`；由 `schema.sql` §12、Alembic `0002_seed_default_users`、`scripts/seed_users.py` 幂等初始化。⚠ 默认密码仅用于开发/验收，上线前必须用 `scripts/create_user.py --update-existing` 修改 |
| 前端 | 新增 `/login` 页；`lib/auth.ts` 本地保存 token 与用户；`apiFetch` 自动附加 `Authorization: Bearer`，401 时用 refresh token 刷新并重试一次；AppShell 显示当前用户/角色与退出 |
| 验证 | `tests/unit/test_auth.py` 51 例（哈希/JWT/登录/刷新/me/停用/角色依赖/受保护接口 401·403 矩阵/用户 upsert）；全量 **248 passed**（234 单元 + 14 DB 集成）；`ruff` 通过；`npm run typecheck` + `npm run build` 16 路由通过；实库迁移 `0002_seed_default_users` 已应用，后端镜像重建并重启，live smoke：admin/user001 登录 200、错误密码 401、`/me` 200/401、refresh 200/401、viewer 调 `POST /runs` 与 `/reviews/pending` 403、admin `/reviews/pending` 200、viewer 订阅归属 user_id=3 且 admin 可删除 |

## 3. 最近一次真实模型实测（2026-12-15，run 29）

配置：DeepSeek `deepseek-flash`（small/medium/strong）+ 本机 Ollama `bge-m3`（1024 维）。

| 项 | 结果 |
|---|---|
| 输入 | 4 篇未分析文档：arXiv cs.AI 论文、Anthropic 官方博客、TechCrunch AI ×2 |
| 结果 | 4/4 `analyzed`；34.5s；11,348 tokens |
| 评分 | 69.35 / 55.50 / 52.50 / 80.45（仅 ≥60 做实体关系抽取） |
| 落库 | 4 篇文章、9 个 chunk；80.45 分文章产出 12 实体 / 8 关系 |
| 证据校验 | 两篇 T2 报道共 4 条编造证据被丢弃 |
| 关键词检索 | 论文标题命中 |
| 向量检索 | 论文标题查询 Top1 命中，相似度 0.8024 |
| 跨语言检索 | 中文查询「多模态智能体长期记忆评测基准」命中英文论文 Top1，相似度 0.5852 |
| 复跑命令 | `backend/scripts/smoke_analyst.py`（见 README §6） |

累计数据库状态（2026-12-15 对齐核对 + 重新生成日报后实测）：`raw_documents` 591（Beat 持续采集增长）、`articles` 9（全部 analyzed）、`article_chunks` 32（全部有 embedding）、`entities` 45、`article_entities` 47、`entity_relations` 26、`eval_cases` 9 / `eval_results` 9（keyword_only，Recall@5=1.0）、`agent_runs` 9 条（succeeded 6 / waiting_review 3，最大 id 81）、`sources` 15/15 启用、**`reports` 1**（id 8，daily 2026-12-15，`reviewing`，9 条引用）、**`report_citations` 9**、**`reviews` 2**（report 8 的 citation_check / dedup_check 均 pass）。说明：对齐核对时曾发现 `reports`/`reviews` 为空（历史行缺失，run 61/74 步骤记录仍在），已通过 API 重新触发 run 81 复现并关闭 TD-D19。

> 环境说明：2026-12-15 晚些时候本机 Ollama 模型被清理且重新拉取失败，W4~W5 当时最终验证使用真实 LLM + 关键词检索降级（`vector_ok=false`）；向量检索与跨语言召回已在此前 run 29 与 DB 集成测试中验证。**2026-12-16 已改用本地 ModelScope ONNX 模型 `D:/models/bge-m3`（`EMBEDDING_PROVIDER=local_onnx`），不再依赖 Ollama**：`smoke_llm.py --skip-llm` 实测 `dim=1024`（冷启动约 3.9s），`scripts/reindex_embeddings.py --all` 重算 32 个 chunk（12.7s），中文查询「多模态智能体的长期记忆评测」检索 Top1 命中 Beyond Recall（相似度 0.5922）。

### 3.1 阶段 1 W4~W5 实测

| 项 | 结果 |
|---|---|
| 日报链路 | run 61：`report.generate_report` 9 篇 / 9 引用 → Reviewer `citation_check` + `dedup_check` 全部 pass → run `waiting_review`；run 74 复跑生成 report_id 7。2026-12-15 对齐核对发现 `reports`/`reviews` 行为空（TD-D19）后，通过 `POST /api/v1/reports` 重新触发 **run 81**：生成 report_id 8（daily，2026-12-15，`reviewing`，9 条引用），Reviewer 两项检查 pass（reviews id 23/24），`/reports` 返回 1 条、`/reviews/pending` 含 1 篇待审报告，TD-D19 关闭 |
| 问答链路 | run 60：真实 DeepSeek 回答 "Beyond Recall" 问题，返回 2 条引用（article 28），token 735/258 |
| 检索 API | 关键词查询 "agent memory benchmark" 命中 article 28；RRF 融合与按文章去重生效 |
| 前端 | 资讯流 9 行、文章详情摘要/证据、混合检索 10 条结果、报告/信源/运行/审核页面构建与浏览器验证通过 |
| 评估回归 | `eval_regression.py --seed --limit 9`：Recall@5 = 100%（本地向量通道） |

## 4. 测试与质量门禁

| 项 | 状态 | 说明 |
|---|---|---|
| 单元测试 | ✅ 304 passed | `cd backend; .venv\Scripts\python.exe -m pytest -q -m "not db"`（2026-12-17 新增信源样本 28 例、L4/话题/校准/标注工具等；不含 DB 集成时 17 个用例 deselected） |
| DB 集成测试 | ✅ 17 passed | 2026-12-17 复跑：`RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" pytest -q` → **321 passed**（304 单元 + 17 DB 集成） |
| 代码检查 | ✅ | `ruff check app scripts tests` |
| 前端 | ✅ | `npm run typecheck` + `npm run build`（16 路由，含新增 `/login`；`apiFetch` Bearer + refresh 自动重试；`/subscriptions`、`/notifications`、`/graph`、`/entities/[id]`） |
| LLM/Embedding 冒烟 | ✅ 4/4 | `scripts/smoke_llm.py`；2026-12-16 LLM 三档（DeepSeek `deepseek-flash`）通过，Embedding 为本地 ONNX `bge-m3`（宿主机 `--skip-llm` `dim=1024` 冷启动约 3.9s；容器内同命令 `dim=1024` 冷启动约 18s）；不再依赖本机 Ollama |
| Langfuse 上报 | ✅ 手工验证 | `scripts/smoke_langfuse.py`（QA run 90、日报 run 91）+ 本地 `collect_source`；通过 Langfuse `/api/public/v2/observations` 确认收到 run:88~91 与 `collector.crawl_source` 观测，`qa.answer` usage 763 tokens |
| 真实模型 E2E | ✅ 手工 | `scripts/smoke_analyst.py`、`scripts/eval_regression.py`（六类评估集，`--judge` 真实 LLM 判定）、趋势解读真实强模型验证；尚未纳入 CI |
| CI | ✅ 实跑通过 | `.github/workflows/ci.yml` 5 个 job；2026-12-17 两次实跑通过：run `50058138820`（commit `41c3561`）与 run `50065857290`（commit `ad7e137`，P1 质量基线）；backend（ruff + 304 单元）、backend-db（pgvector + 17 DB 集成 + eval `--compare` 门禁）、frontend、compose-config 全部 success，可选 `llm-smoke` 按预期 skipped；真实模型冒烟需配置 `LLM_*` Secrets 后手动触发 |

## 5. 下一步

1. **观测余项**：补 T-16 指标/信号 span；Langfuse 看板增加趋势/知识/订阅链路视图；如需精确成本，按 usage 的 cache hit/miss 与峰谷时段分档计价（当前为上限估算，TD-09）。
2. **订阅余项**：订阅命中触发定向 `knowledge.reconcile`（TD-D24）、通知 payload 持久化评估、用户级静音时段。
3. **信源补强**：更多信源按批接入（TD-14 余项）；站点选择器随改版维护，依赖健康检查 `structure_changed` 告警。
4. **质量门禁**：按 `scripts/eval_labels.py` 工作表完成人工复核并 `--promote` 金标（TD-10 余项）；金标达标后把 CI 门禁切到 `--label-source human`；真实模型按需回归（配置 Secrets 后触发 `run_llm_smoke`）、token 级 SSE（TD-D17）。
5. **阈值校准**：在真实转载/同事件样本上运行 `scripts/calibrate_thresholds.py`，人工确认后再调整 `L4_DUPLICATE_THRESHOLD` / 事件归并阈值；外部信号扩展（TD-D22）、知识冲突召回增强（TD-D23）。

详细拆分、验收标准与优先级见 `TECHNICAL-DEBT.md`。

## 6. 更新记录

| 日期 | 变更 |
|---|---|
| 2026-12-14 | 阶段 0 收尾：数据库/Alembic、15 信源、Docker、前端脚手架、冒烟脚本、CI 配置 |
| 2026-12-14 | 一期 Runtime/Orchestrator/LangGraph/Collector/Celery/运行追踪 API 完成并实测 |
| 2026-12-15 | Analyst 分析流水线完成：Vector/Embedding/分块/证据/评分/L4/实体关系；真实模型 4 篇实测与检索验证；110 单元 + 6 DB 测试通过 |
| 2026-12-15 | 阶段 1 W4~W5 完成：混合检索 + 引用问答、日报/周报、Reviewer、业务 API、前端核心页面、评估集 v1；120 单元 + 7 DB 测试通过；报告 run 61、问答 run 60、浏览器验证 |
| 2026-12-15 | 文档拆分：本文件建立；`IMPLEMENTATION-PLAN.md` 承接排期/风险/审核清单；`TECHNICAL-DEBT.md` 建立 |
| 2026-12-15 | **开发进度对齐核对**：复跑验证——单元测试 120 passed / ruff 通过；DB 集成测试 7 passed；前端 `tsc --noEmit` + `npm run build` 通过（13 条路由，修正原记录「15 条」）；RTM 逐行计数与总览一致（95：✅ 43 / 🟡 35 / ⬜ 17 / ⏸ 0）；刷新 DB 计数（raw_documents 591 等）并记录 `reports`/`reviews` 当前为空（TD-D19）；**发现运行中的 api/worker 容器仍是旧镜像（仅 `/runs` 路由），已重新构建镜像并重启**，核对后 OpenAPI 共 22 个路径，`/articles` total=9、`/sources`=15、`/reports`=0、`/reviews/pending` 高分文章 6 篇、`/readyz` ok；修正文档 Q20 引用与技术债重复/过期条目 |
| 2026-12-15 | 重新生成日报验证（关闭 TD-D19）：`POST /api/v1/reports` → run 81 `waiting_review`；report_id 8（daily 2026-12-15，9 条引用）；reviews 2 条 pass；`/reports`=1、`/reviews/pending` reports=1/articles=6；DB 计数同步 |
| 2026-12-15 | Langfuse 应用侧埋点（TD-09 部分完成）：`.env` 写入 LANGFUSE_HOST/PUBLIC_KEY/SECRET_KEY（US cloud）；新增 `app/core/observability.py` 与 `scripts/smoke_langfuse.py`，在 Runtime/LLM/Orchestrator/Collector/Analyst/Reviewer/Report/Search/Review 接入 T-01~T-11、T-15、T-18~T-20；128 单元测试通过；真实上报 run 88~91 与 collector.crawl_source 已用 Langfuse API 核验；注意：后端镜像重建因 PyPI 下载过慢未完成，运行中容器尚未包含本次代码与 LANGFUSE_* 环境变量（见 TD-D13） |
| 2026-12-16 | **Embedding 切换到本地 ModelScope ONNX**：模型目录 `D:/models/bge-m3`（`onnx/model.onnx` + `model.onnx_data` 2.26GB、`tokenizer.json`、CLS pooling，hidden 1024）；`EmbeddingClient` 新增 `local_onnx` provider（ONNX Runtime CPU + tokenizers，sentence_embedding/CLS + L2 归一，线程数与最大长度可配）；`.env`/`.env.example` 改为 `EMBEDDING_PROVIDER=local_onnx` + `EMBEDDING_MODEL_PATH=D:/models/bge-m3`，Docker 经 `EMBEDDING_MODEL_DIR_HOST` 只读挂载到 `/models/bge-m3`；`pyproject.toml` 增 `embedding` extra，`Dockerfile.backend` 安装该 extra；新增 `scripts/reindex_embeddings.py` 并执行 `--all` 重算 32 chunks（12.7s）；`smoke_llm.py --skip-llm` 实测 `dim=1024`（冷启动约 3.9s）；中文查询「多模态智能体的长期记忆评测」Top1 = article 28（Beyond Recall，0.5922）；128 单元 + 7 DB 测试、ruff、`compose config` 通过；RTM NFR-MODEL-01 🟡 → ✅（95：✅ 44 / 🟡 35 / ⬜ 16），TD-16 关闭。**同日重建后端镜像并重启** api / worker-orchestration / worker-collect / beat：`/readyz` ok（embedding `bge-m3` 1024 维）、容器内 `smoke_llm.py --skip-llm` `dim=1024`、`POST /api/v1/search` 中文查询 `vector_ok=true`（Top1 article 28，0.5944），TD-D13 的镜像滞后项关闭 |
| 2026-12-16 | **评估集 v1 扩充与一期期终评审**：新增 `app/services/evaluation.py`（分类 accuracy/macro-F1、实体 micro P/R/F1、去重 P/R、证据可定位率、余弦相似度）与 `tests/unit/test_evaluation.py`（10 用例，单元测试 128 → **138**）；`scripts/eval_regression.py` 扩为五类任务（qa/summary/classification/entity_extraction/dedup），支持 `--seed` 生成用例、`--judge` 真实 LLM 判定（summary 忠实度、classification 重跑）、`--task/--limit/--top-k/--json`，结果写 `eval_results`；实库 seed 53 条用例（summary 9 / classification 9 / entity 6 / dedup 20 / qa 9）、`eval_results` 145 条；实测 qa Recall@5=100%、summary 可定位 100% + 忠实度 91.9%、classification accuracy 77.8%/macro-F1 0.698、entity 落地率 92.7%/关系合法率 100%、dedup 20 负例全对（无正例）；ruff 通过；一期 DoD 逐条核对见 `IMPLEMENTATION-PLAN.md` §1.6 |
| 2026-12-16 | **修复 TD-D20（推理模型空 content）**：`LLMClient._call_openai_compat` 检测到 `content` 为空但 `reasoning_content` 非空（推理吃满 `max_tokens`）时，自动将预算放大到 `max(max_tokens*4, 1024)`（上限 8192）重试一次并累计两次 token；仍为空抛 `LLMError`（含 `finish_reason`、reasoning 长度与建议），不再向上游返回空串；`test_llm_client.py` +3 用例，`pytest` 141 passed、ruff 通过；真实 `deepseek-flash` 以 `max_tokens=16` 调用由必空变为返回 `{"category": "model"}`（tokens 206/62） |
| 2026-12-16 | **阶段 2（二期）实现**：新增 `app/agents/knowledge.py`（事件聚类/归并、canonical 切换、待证实、tag→topic、知识条目+citation、四状态、实体归一合并）、`app/agents/trend.py` + `app/services/trends.py` + `app/collectors/external.py` + 两个提示词（GitHub/HN 外部信号、`heat_v1` 每日指标 upsert、emerging/surging/declining/co_occurrence、强模型证据化解读）；`app/workers/tasks/{knowledge,trend,common}.py` 与 Beat（知识每 30 分钟、指标 00:30、检测 01:00、外部信号 01:30、知识过期 03:00、周趋势 周一 07:00、周报 周一 07:30）；Orchestrator 新增 knowledge 意图并把 composite 链路改为 collect→analyze→knowledge→(trend)→report→reviewer；周报追加趋势/知识章节（`[article_id]` 改写为 `[n]`）；Reviewer 新增 LLM `fact_check`；新增 `/knowledge`、`/entities`、`/topics`、`/graph`、`/trends/*` API 与前端 `/trends`、`/knowledge` 页面；评估集新增 importance_rank 与 `--compare` 批次对比；真实库验证：9 事件（7 corroborated / 2 unverified）、42 主题、45 article_topics、1 fact 知识条目+1 引用、43/47 条主题/实体指标、0 信号（1 天数据未达阈值）；158 单元 + 10 DB 集成测试、ruff、前端 14 路由构建通过；RTM 95：✅ 61 / 🟡 26 / ⬜ 8，二期期终评审见 `IMPLEMENTATION-PLAN.md` §1.7 |
| 2026-12-16 | **阶段 3（三期）实现**：①订阅与通知——`app/services/subscriptions.py`（topic/entity/source/keyword 四类匹配、min_score、realtime/24h/7d 频率闸门、`(subscription_id, article_id)` 去重、SMTP 邮件、Webhook HMAC `X-AI-Radar-Signature` + `NOTIFICATION_MAX_ATTEMPTS` 重试）、`app/workers/tasks/subscriptions.py`、Beat `match-subscriptions`(600s)/`deliver-notifications`(120s)、`/api/v1/subscriptions`（CRUD + run）、`/api/v1/notifications`（列表 + 批量已读）、前端 `/subscriptions`、`/notifications`；②图谱——`/api/v1/graph`、`/entities/{id}` 详情+关系+文章、前端 `/graph`（ECharts force）与 `/entities/[id]`；③政策信源——`seed_sources.py` 新增 `POLICY_SOURCES`（EU AI Act / NIST / 网信办）与 `--include-policy`，`source_healthcheck.py --include-policy`，健康检查 3/3 ok、DB 启用源 18 个、直采各 2 条成功；④MCP——`app/mcp/server.py` 五个只读工具（mcp 2.x `MCPServer`）、`scripts/run_mcp_server.py`（stdio/sse/streamable-http + `--selftest` 5/5 OK）；⑤`docs/DEPLOYMENT.md` 部署与运维手册；测试 **181 passed（168 单元 + 13 DB）**、ruff 通过、前端 `typecheck` + `build` 通过；真实环境 API 验收：`/subscriptions`、`/notifications`、`/graph`（entity/topic）、`/entities/{id}` 均 200，新建 keyword 订阅后 `/subscriptions/run` 返回 `matched=2/created=2/sent=2`，Beat 11 项含 `match-subscriptions`/`deliver-notifications`；验收中修复 `min_score=0` 被默认 60 覆盖的问题（`validate_subscription_payload` 显式判 None）；后端镜像已重建并重启（api / worker-orchestration / worker-collect / beat），`/readyz` ok、启用信源 18/18；RTM 95：✅ 66 / 🟡 26 / ⬜ 3，期终评审见 `IMPLEMENTATION-PLAN.md` §1.8 |
| 2026-12-16 | 文档同步核对：RTM 升级 v3.2——NFR-TRACE-01/02、NFR-COMP-02、NFR-QUAL-02 过期备注修正并 🟡 → ✅，刷新 NFR-TRACE-04/COST-03/OBS-01/OBS-03/ARC-01/QUAL-01、FR-API-08、DEV-07 备注（修正 T-16 描述：为建议级趋势指标/信号检测、尚无独立 span，必填 17 项全部落地）；实库核对 `eval_cases` 64 / `eval_results` 146；TECHNICAL-DEBT 关闭 TD-07、TD-D16，刷新 TD-09/TD-10 与 §3 风险表过期条目，统一 TD-D17/D11 优先级归属；计数 95：✅ 70 / 🟡 22 / ⬜ 3；生成 `docs/COMPLETION-REPORT.md` 并同步计数 |
| 2026-12-16 | **CI 流水线完善**：`.github/workflows/ci.yml` 扩展为 4 个 job——`backend`（安装 `.[dev,agent,collector,storage,mcp]` + ruff + 单元 `pytest -q -m "not db"`）、`backend-db`（`pgvector/pgvector:pg16` 服务 + 用镜像内 psql 执行 `schema.sql` + `RUN_DB_TESTS=1` 全量 `pytest -q`，覆盖 181 例）、`frontend`（npm ci + typecheck + build）、`compose-config`（默认与 `--profile frontend` 校验）；新增 `workflow_dispatch` 与 `permissions: contents: read`。本地等价验证：ruff 通过、单元 168 passed/13 deselected、含 DB 181 passed、tsc + next build 通过、compose config 通过。远端 `origin` 已可达（`userdodo3708/AI_news`），待提交推送后首次实跑（DEV-08/TD-18 仍为 🟡） |
| 2026-12-16 | **NFR-PERF-01 性能统计落地**：新增 `app/services/perf.py`（端到端口径 `articles.analyzed_at − raw_documents.fetched_at`，仅 `status IN ('analyzed','reviewed')` 且无 `duplicate_of`；线性插值 P50/P95/P99；目标判定 pass/fail/insufficient_samples/no_data；按本地日聚合）、`scripts/perf_report.py`（`--days/--since/--until/--target-minutes/--min-samples/--slowest/--json/--database-url`，附带 succeeded Agent 运行耗时）、`tests/unit/test_perf_report.py`（7 用例）；实库试跑 `--days 0`：9 篇样本 P50=621.33 / P95=634.97 分钟（手工隔日分析 + 样本不足 100 条 → `insufficient_samples`，不构成达标结论），succeeded run P50=0.05 / P95=0.88 分钟；ruff 通过、单元 **175 passed**（+7）、含 DB 合计 **188**；RTM 升 v3.3：NFR-PERF-01 ⬜ → 🟡、备注改准确（已有时间戳/`latency_ms`/Langfuse 基础埋点，缺持续调度样本与压测）；计数 95：✅ 70 / 🟡 23 / ⬜ 2 |
| 2026-12-16 | **FR-RPT-01 单条资讯解读与重点推荐**：新增 `app/prompts/report.py`（`report.interpret.v1`）、`app/services/interpretation.py`（材料构造、提示词、证据子串校验/丢弃、T3/T4 或待证实不得「重点关注」并注明待证实、两次校验失败/模型不可用降级模板、Markdown 渲染与还原）、`app/services/recommendations.py`（重点推荐/值得关注/一般关注 + 可解释理由）；ReportAgent 新增 `interpret_article`（强模型 → 写 `reports(custom)` + `report_citations[1]` → 同 run Reviewer `citation_check`，未发布报告复用）；API `GET /api/v1/articles/recommended`（默认 `final_score ≥ 75` 最近 7 天，`limit/min_score/days/category/source_id`）、`GET /api/v1/articles/{id}/interpretation`、`POST /api/v1/articles/{id}/interpret`；前端资讯流「重点推荐」与文章详情「单条解读」卡片；测试新增 `tests/unit/test_interpretation.py` 8 例与 1 DB 集成用例；ruff、前端 typecheck/build 通过；单元 **183 passed**、含 DB **197 passed**；RTM v3.4：FR-RPT-01 ⬜ → ✅，计数 95：✅ 71 / 🟡 23 / ⬜ 1 |
| 2026-12-17 | **README 按「合格 README 12 模块」规范重构**：按 `02一个合格的README文档.md` 组织为项目介绍 / 核心功能 / 技术栈 / 系统架构 / 项目目录 / 环境要求 / 安装部署 / 配置说明 / 使用示例 / 核心流程 / 开发规范 / 后续规划 12 节，补齐信源分级、Beat 11 项调度、订阅匹配规则、MCP 客户端配置与单条解读示例；历史实测细节保留在本文档；同步 RTM v3.4 计数（71/23/1）与测试 197（183 单元 + 14 DB）；重新生成 `docs/source-health-report-policy.json`（政策源 3/3 ok，首次运行遇 TLS/连接抖动，重跑恢复） |
| 2026-12-17 | **认证与 RBAC 落地（NFR-SEC-01 / FR-API-08，TD-08 关闭）**：新增 `app/core/security.py`（Argon2id、JWT access/refresh、`get_current_user`、`require_admin/editor/viewer`）、`app/api/v1/auth.py`、`app/services/users.py`、`scripts/{create_user,seed_users}.py`；`schema.sql` §12 + Alembic `0002_seed_default_users`；写接口/审核/发布/订阅通知按角色保护（401/403），订阅与通知按用户隔离；前端 `/login` + Bearer 自动刷新；`test_auth.py` 51 例；实库迁移并 live smoke 通过，全量 248 passed；新增 TD-D26 |
| 2026-12-17 | **P1 上线前收口（成本 / 密码 / 门禁 / 生产安全）**：①TD-09 成本口径——新增 `app/services/pricing.py`（`pricing_v1`，`LLM_*_INPUT/OUTPUT_PRICE_PER_1K` → `estimate_cost`/`cost_details`）、`LLMResponse.cost_usd`、Langfuse `cost_details` 上报、`GET /api/v1/meta/pricing`，Runtime/Analyst/Knowledge/Trend/Reviewer/Report/QA 记录点归集到 `agent_runs.cost_usd`；②TD-D26——`schema.sql`/Alembic 不再写死弱密码（生产跳过种子），`seed_users.py`/`create_user.py` 支持 `--random`（仅打印一次）与 `--allow-weak`，生产拒绝弱密码/纯数字/短密码；③TD-10/TD-18——`regression_gate` + `eval_regression --compare --fail-on-regression --max-regression`（回退退出码 2），CI 扩为 5 job（新增门禁 step 与可选 `llm-smoke`）；④TD-D12/NFR-SEC-02——`deploy/docker-compose.prod.yml`（scram-sha-256 + 必填密码）、`.env.production.example`、`app/core/security_checks.py`（生产 JWT/CORS/DB 密码/Webhook/S3/初始密码校验，错误拒绝启动）、`scripts/security_check.py`；测试 **269 passed（255 单元 + 14 DB）**、ruff、前端 typecheck/build、基础与生产 compose `config` 通过；实库 `security_check.py` 正确告警 admin/user001 仍为开发密码；RTM v3.6 计数 95：✅ 74 / 🟡 20 / ⬜ 1 |
| 2026-12-17 | **补全模型单价（TD-09）**：按 DeepSeek API 文档 `deepseek-flash` 价格（每 1M tokens：输入缓存未命中 $0.3 峰值 / $0.15 非峰值；输出 $1.2 / $0.6；缓存命中 $0.006 / $0.003）配置三档单价为输入 **0.0003**、输出 **0.0012** USD/1K（峰值+缓存未命中，保守上限），`PRICING_VERSION=pricing_v2`；同步 `.env`、`.env.example`、`.env.production.example` 与 `pricing.py` 文档；`/api/v1/meta/pricing` 可核对；成本未区分 cache hit 与峰谷，实际费用 ≤ 估算值（余项见 TD-09） |
| 2026-12-17 | **CI 托管平台实跑通过（DEV-08 / TD-18 关闭）**：提交 `41c3561` 推送 `main` 触发 GitHub Actions run `50058138820`；`Backend lint & unit tests`（255 单元）、`Backend DB integration tests`（pgvector + 14 DB 集成 + `eval_regression --compare --fail-on-regression` 门禁）、`Frontend typecheck & build`、`Docker Compose config validation` 4 个 job 全部 success；`Optional real-LLM smoke` 按预期 skipped（未配置 Secrets/未勾选）；远程 `origin` 快进后推送成功；RTM v3.7/v3.8 计数 95：✅ 75 / 🟡 19 / ⬜ 1 |
| 2026-12-17 | **P1 质量基线（TD-17/D07/D25、TD-10、TD-D01/D03/D21）**：①采集解析——新增 `backend/tests/fixtures/sources/`（18 源最小样本）与 `test_source_fixtures.py`（28 例：RSS/Atom/GitHub JSON/HTML、GBK 编码、分页、JS 壳页渲染与降级）；`app/collectors/html_extract.py`（站点选择器 CSS→XPath、编码兜底、OG/JSON-LD 元数据、query/path 分页）、`app/collectors/render.py` + `fetch_playwright`（缺浏览器降级 HTTP 并标记）；`source_healthcheck.py` 增加 `structure` 指纹/`structure_changed`/Playwright 分支；政策源选择器、标题粒度、编码与分页按样本校准。②评估——`eval_cases.label_source/labeled_by/labeled_at`（schema.sql + Alembic `0003_eval_label_source`）、`scripts/eval_labels.py`（工作表导出/回填/`--promote` 金标/统计）、`eval_regression.py` 按信源轮转扩量（`--seed-limit`）与 `--label-source auto`（有金标优先 human）。③判重/实体/话题——`pipeline.dedup.multi_chunk_similarity` + Analyst 多 chunk 最大相似度判重（审计写 `agent_steps`）、Knowledge 实体向量候选+LLM 确认合并（`merged_into` + `external_ids.merges` 审计）、`services/topic_discovery.py`（BERTopic 优先、TF-IDF 回退）+ `knowledge.discover_topics` + Beat `discover-topics` 02:30、`scripts/calibrate_thresholds.py`（L4/事件阈值扫描，样本不足带 warning）。测试 **321 passed（304 单元 + 17 DB 集成）**、ruff 通过；实库已应用迁移 `0003_eval_label_source`；TD-17/D01/D03/D07/D21/D25 关闭，TD-10 余人工金标；RTM v3.9 计数 95：✅ 76 / 🟡 18 / ⬜ 1；推送 `ad7e137` 后 CI run `50065857290` 4 个常规 job 全部 success、可选 LLM 冒烟 skipped |
