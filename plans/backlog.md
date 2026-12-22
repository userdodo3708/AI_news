# AI Radar 技术债与遗留问题（TECHNICAL-DEBT）

> 最后更新：2026-12-17
> 范围：未实现功能、已知缺陷/遗留问题、规划级风险、后续补全计划。
> 关联：需求级状态见 `REQUIREMENT_TRACEABILITY_MATRIX.md`；排期与风险原始登记见 `IMPLEMENTATION-PLAN.md`；当前进度见 `PROGRESS.md`。
> 维护方式：新增技术债时分配 `TD-*` 编号并写清「现状 / 影响 / 优先级 / 补全计划 / 验收」；关闭时标注日期与验证证据，不直接删除记录。

## 0. 优先级定义

| 优先级 | 含义 |
|---|---|
| **P0** | 阻塞一期 MVP 验收或存在数据正确性/合规风险，优先处理 |
| **P1** | 一期收尾或上线前必须补齐，影响质量、可观测性或运维 |
| **P2** | 二期/三期范围，或可用人工流程临时替代 |
| **P3** | 体验优化、扩展能力，可延后 |

## 1. 未实现功能（按模块）

| 编号 | 功能 | 现状 | 影响 | 优先级 | 后续补全计划 / 验收 | 关联需求 |
|---|---|---|---|---|---|---|
| TD-01 | Knowledge Agent：事件聚类/归并、`article_topics`、实体归一强化、`knowledge_items` 四状态与「待证实」 | **✅ 已关闭（2026-12-16）**：`app/agents/knowledge.py` 实现事件归并（余弦 0.85 + 标题/实体重叠）、canonical T1 优先、`article_topics`（tag→topic）、知识条目 + 强制 citation、superseded/disputed/outdated、实体归一化合并；**2026-12-17 补齐向量/LLM 实体合并（TD-D03）与 BERTopic/TF-IDF 候选话题（TD-D21）** | 冲突召回仍有限（TD-D23） | ✅ 关闭 | 验收：`test_phase2_db.py`（事件合并/unverified/知识引用/实体合并）、`test_quality_baseline_db.py`（向量合并/话题聚类）；真实库 9 事件 / 42 主题 / 1 知识条目 | FR-KB-01~05、FR-KB-07、NFR-TRACE-02/03 |
| TD-02 | 混合检索（关键词 + 向量 RRF）与 `/search` 接口 | **✅ 已关闭（2026-12-15）**：`app/services/search.py` + `/api/v1/search`，tsquery OR + 停用词 + 按文章去重，向量失败自动降级 | — | ✅ 关闭 | 已验收：`test_phase1_utils.py`、`test_phase1_db.py`、评估 Recall@5 100%（本地向量通道） | FR-KB-06、FR-API-03 |
| TD-03 | 带引用问答 `/qa`（含流式） | **✅ 已关闭（2026-12-15）**：强模型 + 引用校验 + 无证据拒答；`/qa` 支持 SSE 事件（整段 delta） | 非 token 级流式（见 TD-D17） | ✅ 关闭 | 已验收：真实 LLM run 60 返回 2 条引用；集成测试覆盖 qa | FR-KB-07、FR-QA-02 |
| TD-04 | Report Agent：每日简报、周报、专题报告与 `report_citations` | **✅ 已关闭（2026-12-20）**：新增 `report_type=topic` 专题报告（`_render_topic_report` 时间线/对比表/待证实/引用列表）+ 强模型编辑摘要（`report.topic_editor.v1`，校验 `[n]` 引用，失败/不可用降级模板）+ orchestrator/API/前端入口（`topic_id`/`focus`） | 日报/周报仍为确定性模板（LLM 编辑仅用于专题摘要） | ✅ 关闭 | 验收：`test_report_insights.py`、`test_orchestrator.py`、`test_topic_report_db.py`；350 passed；详见 `docs/changes/015-topic-report.md` | FR-RPT-01~04 |
| TD-05 | Reviewer：事实校验、引用核查、去重校验、人工抽检 | **✅ 已关闭（2026-12-16）**：规则通道 + LLM `fact_check`（逐句核查引用证据，失败降级不阻断） | — | ✅ 关闭 | 验收：`test_report_insights.py`（核查抽样）、`test_phase1_db.py`；LLM 不可用时记录 skipped | FR-QA-01~04 |
| TD-06 | 资讯/文章/信源/报告/审核 API | **✅ 二期补齐知识/实体/主题/图谱/趋势 API（2026-12-16）** | 评估用例管理 API 未实现 | **P2** | 按 §7.6 补评估用例/触发 API | FR-API-02~07 |
| TD-07 | 前端业务页面 | **✅ 已关闭（2026-12-16）**：二期 `/trends`、`/knowledge`，三期 `/graph`、`/entities/[id]`、`/subscriptions`、`/notifications` 均已上线，FR-FE-01~10 全部 ✅ | 运行追踪页 SSE 实时流未接入（FR-FE-09 备注） | ✅ 关闭 | 验收：`npm run typecheck` + `next build`（14 条路由）通过 | FR-FE-01~10 |
| TD-08 | 认证与 RBAC（JWT、`/auth/*`、`/me`） | **✅ 已关闭（2026-12-17）**：`app/core/security.py`（Argon2id 哈希、JWT access/refresh、`get_current_user`、`require_admin/editor/viewer`）、`app/api/v1/auth.py`（`POST /auth/login` 邮箱或裸账户名、`POST /auth/refresh`、`GET /me`）、`app/services/users.py` + `scripts/create_user.py` / `scripts/seed_users.py`（默认账号 admin / 123456、user001 / 123456）、`schema.sql` §12 与 Alembic `0002_seed_default_users` 幂等种子；写接口/审核/发布/订阅通知接口按 §9 角色矩阵保护（401/403），订阅/通知按用户隔离（admin 可管理全部）；前端 `/login`、Bearer 自动附加与 refresh 轮换；`tests/unit/test_auth.py` 51 例 | — | ✅ 关闭 | 验收：`test_auth.py`（哈希/JWT/登录/刷新/me/停用/角色依赖/受保护接口 401/403 矩阵/用户 upsert）51 passed，全量 **248 passed**（234 单元 + 14 DB 集成）、ruff、前端 typecheck+build（16 路由）通过；实库应用迁移 `0002_seed_default_users` 写入 admin/user001，重建 API 镜像并 live smoke 通过；默认账号弱密码见 TD-D26 | NFR-SEC-01、FR-API-08 |
| TD-09 | Langfuse 轨迹埋点 T-01~T-24 | **🟡 部分完成（2026-12-17 补齐成本口径）**：必填 17 项（T-01~T-06、T-08~T-10、T-12~T-15、T-17~T-20）全部落地；建议级 T-07、T-11 已落地，T-16（趋势指标计算与信号检测）尚无独立 span；`trend.explain` generation 经真实强模型验证；**模型单价表与 `cost_usd` 已实现**：`LLM_*_INPUT/OUTPUT_PRICE_PER_1K` → `estimate_cost` → `agent_runs.cost_usd` + Langfuse `cost_details`，`/meta/pricing` 暴露 `pricing_v2`；generation 上报 `model`/`pricing_version`；**单价已按 DeepSeek 官网 `deepseek-flash` 配置**（峰值+缓存未命中：输入 $0.3/1M、输出 $1.2/1M） | T-16、T-21~T-23（建议）与 T-24（可选）按需；成本为上限估算，未区分缓存命中与峰谷 | **P1（余项）** | 补 T-16 指标/信号 span；T-21~T-24 按需；Langfuse 看板增加知识/趋势视图；如需精确成本，按 usage 的 cache hit/miss 与峰谷时段分档计价 | NFR-OBS-01/03、NFR-COST-04 |
| TD-10 | 评估集与回归（`eval_cases`/`eval_results`） | **🟡 首批人工金标已入库（2026-12-22）**：`eval_cases.label_source` + `labeled_by`/`labeled_at`（迁移 `0003_eval_label_source`）；`eval_labels.py` 工作表导出/导入/`--promote`/`--summary`；`--seed` 按信源轮转扩量；`--compare --label-source` 分流对比；CI `--compare` 门禁已接入。**2026-12-22 完成 64 条人工金标**（标注人 userdodo3708，AI 辅助逐条原文核对：dedup 30 / qa 9 / summary 9 / classification 9 / entity 6 / importance 1，含 6 处标注修正，依据见 `docs/testing/test-cases/eval.md` §1）；`--compare --label-source human --json` 已输出四维对比报告 | dedup 金标无正例（真实转载样本不足）；样本受本地库文章量限制；CI 门禁尚未切换到 human | **P1（余项）** | 补真实转载正例后校准 L4/事件阈值（`calibrate_thresholds.py`）；金标规模扩到团队确认值后把 CI 门禁切到 `--label-source human`；清理/隔离合成夹具文章（id 506-511）衍生的 baseline 用例 | NFR-QUAL-01/03、NFR-TEST-01 |
| TD-11 | Trend Agent 与外部信号（GitHub stars/forks、HN、指标与信号） | **✅ 已关闭（2026-12-16）**：`app/agents/trend.py` + `app/services/trends.py` + `app/collectors/external.py`：GitHub/HN 采集、`heat_v1` 每日指标 upsert（回溯 14 天）、emerging/surging/declining/co_occurrence、强模型证据化解读、Beat 调度 | 外部信号源仅 GitHub/HN（TD-D22）；BERTopic 未实现（TD-D21） | ✅ 关闭 | 验收：`test_phase2_db.py`（指标>0、emerging 有 evidence、外部信号 4 类）；真实库 43/47 指标行 | FR-TRD-01~04 |
| TD-12 | 订阅与通知（站内/邮件/Webhook） | **✅ 已关闭（2026-12-16）**：`app/services/subscriptions.py`（四类目标匹配 + 关键词 AND + min_score 过滤、frequency 闸门、`(subscription_id, article_id)` 去重、SMTP 邮件、Webhook HMAC `X-AI-Radar-Signature` + 失败重试上限）、`app/workers/tasks/subscriptions.py`、`/api/v1/subscriptions`、`/api/v1/notifications`、`/subscriptions` 与 `/notifications` 前端页；Beat 增加 `match-subscriptions`(600s)/`deliver-notifications`(120s) | 「重大变化自动更新知识条目」未接通知通道（TD-D24） | ✅ 关闭 | 验收：`test_subscriptions_utils.py`、`test_phase3_db.py`（匹配/去重/签名头/失败重试/达上限跳过）；真实库匹配与投递接口 200 | FR-SUB-01~03 |
| TD-13 | 实体/主题图谱页与图谱 API | **✅ 已关闭（2026-12-16）**：`/api/v1/graph`（实体/主题、depth 1~2）、`/entities/{id}`（详情 + 关系 + 文章）、`/entities/{id}/relations`；前端 `/graph`（ECharts force）、`/entities/[id]` | 图谱仅两跳、无布局持久化 | ✅ 关闭 | 验收：OpenAPI 路径存在、`test_phase2_db.py` 图谱查询；前端 `tsc` + `next build` 通过 | FR-API-04、FR-FE-04 |
| TD-14 | 政策类信源与更多信源 | **🟡 第四批 7 源已接入（2026-12-20）**：`BATCH2_SOURCES`（Google Research Blog / Microsoft Research Blog / Qwen Blog / The Verge AI / MIT Technology Review AI / Latent Space / Lil'Log）+ `--include-batch2`；健康检查 7/7 ok（`docs/source-health-report-batch2.json`）；7 个 fixtures；此前政策源 3/3 ok（`--include-policy`） | VentureBeat AI 健康检查 429 暂缓；更多信源仍可按批推进 | **P2（余项）** | 继续按 `sources.md` 逐批健康检查 + fixtures 后启用；VentureBeat 后续重试 | FR-COL-01、NFR-REL-01 |
| TD-15 | MCP Server 封装内部工具 | **✅ 已关闭（2026-12-16）**：`app/mcp/server.py` 只读工具 `search_articles`/`get_article`/`search_knowledge`/`get_trend_overview`/`list_sources`（mcp 2.x `MCPServer`）；`scripts/run_mcp_server.py` 支持 stdio/sse/streamable-http + `--selftest`；接入说明写入 `docs/DEPLOYMENT.md` | 统一鉴权与限流未实现（内网 stdio 使用） | ✅ 关闭 | 验收：`test_mcp_server.py`（5 工具注册）；`--selftest` 5/5 OK（向量检索命中 article 28、趋势日期 2026-12-15、信源 18） | 技术栈 MCP |
| TD-16 | Embedding 重建索引脚本 `reindex_embeddings.py` | **✅ 已关闭（2026-12-16）**：`backend/scripts/reindex_embeddings.py` 支持按 `embedding_model` 增量重算、`--all` 全量、`--limit`/`--batch-size`/`--dry-run`/`--database-url`；已用本地 ONNX `bge-m3` 全量重算 32 chunks（12.7s，2.52 chunk/s） | — | ✅ 关闭 | 已验收：换模型/路径后执行 `reindex_embeddings.py`（默认只补 `embedding IS NULL` 或 `embedding_model` 不一致的行），随后检索与评估回归通过（Recall@5 100%） | NFR-MODEL-01 |
| TD-17 | 每信源验收样本与 Playwright 适配器 | **✅ 已关闭（2026-12-17）**：新增 `backend/tests/fixtures/sources/`（一期 15 源 + 3 政策源的最小 RSS/Atom/JSON/HTML 样本）；`app/collectors/html_extract.py` 提供站点选择器（常用 CSS→XPath）、编码兜底（响应头/meta/charset_normalizer，gb2312/gbk→gb18030）、OpenGraph/JSON-LD 元数据、query/path 分页；`app/collectors/render.py` + `fetch_playwright` 支持 Playwright，缺依赖/浏览器时自动降级 HTTP 并标记 `render=fallback_http`；`source_healthcheck.py` 输出 `structure` 指纹并在下次报告对比时告警「疑似结构变化」 | Playwright 浏览器未在 CI 安装（单测注入 renderer 覆盖渲染/降级；真实浏览器需 `playwright install chromium`） | ✅ 关闭 | 验收：`test_source_fixtures.py`（28 例：逐源解析、GBK 分页、JS 壳页渲染、降级）+ `test_collector.py` 共 37 passed；健康检查报告新增 `structure` / `structure_changed` | FR-COL-02、NFR-REL-01、NFR-TEST-01 |
| TD-18 | CI 实跑与真实模型 E2E 纳入流水线 | **✅ 已关闭（2026-12-17）**：推送 `41c3561` 到 `main` 后 GitHub Actions 首次完整实跑通过——Backend lint & unit（255）、Backend DB integration（pgvector + eval `--compare` 门禁）、Frontend typecheck & build、Docker Compose config 4 个 job 全部 success，`Optional real-LLM smoke` 按预期 skipped（未配置 Secrets/未勾选）；run id `50058138820`；**P1 质量基线提交 `ad7e137` 后 run `50065857290` 再次 4 job success（304 单元 + 17 DB 集成）** | 真实模型 E2E 仍需在仓库配置 `LLM_*` Secrets 后手动触发 | ✅ 关闭 | 验收：`https://github.com/userdodo3708/AI_news/actions/runs/50065857290`；本地等价命令 321 passed、ruff、前端构建通过 | DEV-08、NFR-TEST-01 |

## 2. 已知缺陷与遗留问题

| 编号 | 问题 | 现状与影响 | 优先级 | 处理计划 / 临时缓解 |
|---|---|---|---|---|
| TD-D01 | L4 去重只比较首 chunk 最近邻 | **✅ 已关闭（2026-12-17）**：Analyst 改为多 chunk 最大相似度判重（`pipeline.dedup.multi_chunk_similarity`：chunk 两两最大 + 质心；`l4_max_chunks` 默认 12），审计写入 `agent_steps.output.l4`（best_chunk_index/similarity/threshold）；评估 `run_dedup` 与校准脚本复用同一口径 | ✅ 关闭 | 验收：`test_l4_dedup.py` + 集成 `test_quality_baseline_db.py`（首 chunk 不同、第二 chunk 相同仍判重）；阈值 0.95 可用 `scripts/calibrate_thresholds.py` 复核 |
| TD-D02 | Analyst 未写 `article_topics` | **✅ 已由 Knowledge Agent 承担（2026-12-16）**：`knowledge.py` 按文章 tag 建主题并写 `article_topics`（origin=discovered/candidate） | 主题由 tag 派生，非 BERTopic 聚类（TD-D21） | ✅ 关闭 | 后续可让 Analyst 输出候选标签、Knowledge 负责归并 | FR-KB-01、TD-01 |
| TD-D03 | 实体归一仅 canonical + 别名精确匹配 | **✅ 已关闭（2026-12-17）**：在归一化精确合并之上新增向量候选合并（同类型、余弦 ≥ `entity_merge_similarity` 0.92）→ 中档 LLM 确认（`entity_merge_llm_confirm`；LLM 不可用/失败时仅接受 ≥ 0.97 自动阈值）；合并保留 `merged_into` 并在目标 `external_ids.merges` 记录来源/相似度/方式/时间；`entity_merge` span + `entity_merge_judge` step 可审计 | 向量合并依赖 Embedding 可用；无人工合并/拆分 UI（后续入口） | ✅ 关闭 | 验收：`test_quality_baseline_db.py::test_entity_vector_merge_with_llm_confirmation_and_audit`（fake embeddings + FakeLLM 确认，断言 merged_into 与审计） | TD-01、FR-KB-01 |
| TD-D04 | token 预算按「篇」检查，不在单篇中途强制 | 单篇多阶段调用可能小幅超出批次预算 | P2 | 在 `_llm_json` 每次累计后检查并抛 `BudgetExceeded`；或按阶段预留预算 |
| TD-D05 | 真实模型 JSON 截断 | 已在重试时放宽 `max_tokens`（上限 6000）并提示压缩结构，但超长输出仍可能失败 | P1 | 控制输入正文与抽取数量；监控 `agent_steps` 错误率；必要时拆分抽取调用或使用更稳的 JSON 模式 |
| TD-D06 | 失败节点恢复为「新线程重跑」 | 不是从失败节点精确续跑，可能重复已完成节点 | P2 | 细化 LangGraph 检查点与节点幂等；对写库节点使用唯一键/幂等 upsert |
| TD-D07 | HTML 采集为通用启发式 | **✅ 已关闭（2026-12-17）**：站点级选择器（GitHub Trending/机器之心/HF Papers/Anthropic/政策源等）+ 元数据兜底（选择器→OG/Twitter→JSON-LD→time[datetime]）+ Playwright 渲染与 HTTP 降级；详情页作者/发布时间缺失不再阻塞采集，选择器未命中由健康检查标记降级 | 选择器需随站点改版维护（结构变化告警已接入健康检查） | ✅ 关闭 | 验收：`test_source_fixtures.py`（逐源选择器/元数据/渲染/降级）+ 健康检查 `structure` 指纹 |
| TD-D08 | 本地 LLM 请求未绕系统代理 | 仅 Embedding 客户端对 localhost/host.docker.internal 关闭 `trust_env`；本机代理开启时，本地 Ollama LLM 仍可能 502 | P2 | 将 `app/core/http.py` 的本地地址判断复用到 `LLMClient`（按 URL 选择 client）；文档标注代理注意事项 |
| TD-D09 | 中文关键词检索依赖应用层 jieba + `simple` 配置 | 已改为 tsquery OR + 停用词过滤，提升问句召回；仍无词干/同义词 | P2 | 评估 jieba 自定义词典与同义词；中文样本评测；必要时考虑 `zhparser`/`pg_jieba` |
| TD-D17 | 问答 SSE 为整段 delta | `/qa?stream=true` 先完成生成再一次性推送 answer，不是逐 token 流式 | P2 | LLM 客户端增加流式接口，按 token 转发 SSE；前端逐字渲染 |
| TD-D16 | 复合任务的 trend/knowledge 节点失败 | **✅ 已关闭（2026-12-16）**：默认注册表已注册全部 7 个 Agent（orchestrator/collector/analyst/knowledge/trend/report/reviewer），composite 链路 collect→analyze→knowledge→(trend)→report→reviewer 由真实 Agent 执行；`PendingAgent` 仅保留于 `registry.py` 供测试模拟失败（`test_unimplemented_agent_fails_run_with_clear_error`） | ✅ 关闭 | 验收：`test_orchestrator.py`（二期 composite 链路）、`test_collector_db.py`（composite 端到端） | FR-RUN-01/02 |
| TD-D10 | 长文只分析/索引前 12000 字 | 超长文章尾部事实与检索内容缺失 | P2 | 分块阶段可超过分析上限：摘要用截断正文，向量化覆盖全文（需评估成本）；或分段摘要 |
| TD-D11 | 快照保留 180 天仅配置 | **✅ 已关闭（2026-12-20）**：`app/core/storage.py::delete_snapshot` + `app/services/maintenance.py::cleanup_snapshots`（dry-run / `raw_meta.snapshot_cleanup` 审计 / 失败保留路径）+ Celery `maintenance.cleanup_snapshots`（Beat 每日 04:00）+ `scripts/cleanup_snapshots.py` CLI；测试 `test_snapshot_cleanup.py`、`test_maintenance_db.py` | 仅清理数据库已登记快照（孤儿对象另评） | ✅ 关闭 | 验收：dry-run/成功/失败/幂等/保留期过滤测试通过；333 passed；详见 `docs/changes/010-snapshot-retention-cleanup.md` |
| TD-D12 | 本地 PostgreSQL trust 认证 | **✅ 已关闭（2026-12-17）**：新增 `deploy/docker-compose.prod.yml`（`scram-sha-256` + `${POSTGRES_PASSWORD:?}` 必填 + api/worker/beat 连接串带密码）、`.env.production.example`、`app/core/security_checks.py`（生产 DATABASE_URL 无密码即报错并拒绝启动）与 `scripts/security_check.py`；基础 compose 保持本地 trust，生产用覆盖文件启动 | 开发环境仍为 trust（仅 127.0.0.1）；真实生产部署需运维按模板填写 `.env.production` | ✅ 关闭 | 验收：生产 compose `config` 通过；模拟 `APP_ENV=production` 自检正确报出 SEC-DB；`test_security_checks.py` 7 例通过 |
| TD-D13 | 环境相关未验证项 | 前端 Docker 镜像因 node 镜像拉取超时未构建；MinIO 使用替代镜像；CI 未实跑；~~2026-12-15 后端镜像重建未完成~~ → **2026-12-16 已解决**：`docker compose build api` 成功（安装 `.[collector,agent,storage,embedding]`），api / worker-orchestration / worker-collect / beat 已按新镜像重建并挂载 `D:/models/bge-m3`；容器内 `smoke_llm.py --skip-llm` = `dim=1024`（冷启动约 18s），`/readyz` ok，中文查询 `vector_ok=true`（Top1 article 28，0.5944）；**同日三期代码亦已随新镜像上线**：`/api/v1/subscriptions`、`/api/v1/notifications`、`/api/v1/graph` 均 200 | P2 | 剩余：前端容器构建、生产镜像来源确认、CI 实跑；后续改动后端代码/依赖后仍需重复 `build api` + `up -d` |
| TD-D14 | 真实模型冒烟未自动化 | `smoke_analyst.py` 手工执行，消耗费用 | P2 | 定时/按需在隔离环境运行，记录 run_id 与结果；不纳入每次 PR 阻塞门禁 |
| TD-D15 | `agent_runs.checkpoint` 与 PostgresSaver 双份状态 | 以 checkpointer 为恢复依据，摘要字段用于 API 展示，存在口径不一致风险 | P2 | 明确唯一事实源；finalize 时只写摘要并校验一致性 |
| TD-D19 | 当前库 `reports` / `report_citations` / `reviews` 表为空（2026-12-15 对齐核对发现） | **✅ 已关闭（2026-12-15）**：历史行缺失原因未完全定位（应用代码无删除 `reports` 的逻辑）；已通过 `POST /api/v1/reports` 重新触发 run 81 复现——report_id 8（daily，2026-12-15，`reviewing`，9 条引用），Reviewer `citation_check` / `dedup_check` 均 pass 并写入 reviews（id 23/24） | ✅ 关闭 | 验收：DB `reports`=1、`report_citations`=9、`reviews`=2；`GET /api/v1/reports` 返回 1 条、`GET /api/v1/reviews/pending` 含 1 篇待审报告；后续继续观察是否再次丢失 |
| TD-D20 | 短输出场景下推理型 LLM 返回空 content | **✅ 已关闭（2026-12-16）**：`_call_openai_compat` 新增推理内容兜底——当 `content` 为空且 `reasoning_content` 非空（`finish_reason=length`，推理吃满 `max_tokens`）时，自动把 `max_tokens` 放大到 `max(max_tokens*4, 1024)`（上限 8192）重试一次，token 用量按两次累计；仍为空则抛 `LLMError` 并附带 `finish_reason`/reasoning 长度与建议，不再把空串当正常结果 | — | ✅ 关闭 | 验收：`test_llm_client.py` 新增 3 用例（自动重试成功 / 两次仅推理报错 / 无推理的空输出保持原行为），`pytest` 141 passed；真实 `deepseek-flash` 以 `max_tokens=16` 调用（原本必空）经自动重试返回 `{"category": "model"}`，tokens 206/62 | NFR-COST-03 |
| TD-D21 | BERTopic 候选话题发现与阈值校准 | **✅ 已关闭（2026-12-17）**：`app/services/topic_discovery.py`（`auto` 优先 BERTopic/HDBSCAN，缺依赖回退确定性 TF-IDF 贪心聚类）+ Knowledge `discover_topics` 动作（写 `topics(origin=discovered,status=candidate)` 与 `article_topics`，`is_emerging` 按近 7 天/前窗口判定）+ Beat `discover-topics` 02:30 + Orchestrator 话题意图；`scripts/calibrate_thresholds.py` 用 eval/事件样本扫描 L4 与事件归并阈值（`sweep_event_threshold` 以 balanced accuracy 选点） | BERTopic 真实后端需 `trend` extra（CI 未安装，仅回退路径被单测覆盖）；阈值建议需人工确认后上线 | ✅ 关闭 | 验收：`test_topic_discovery.py`（聚类/新兴/后端探测）、`test_calibration.py`、集成 `test_quality_baseline_db.py::test_discover_topics_writes_candidate_topics_and_article_links`；报告输出 `docs/threshold-calibration.json`（样本不足时带 warning） | FR-TRD-03、FR-KB-02、NFR-TRACE-01 |
| TD-D22 | 外部信号来源有限 | **✅ 已关闭（2026-12-20）**：`external.py` 新增 HF 模型页（`hf_likes`/`hf_downloads`）与 Reddit 帖子（`reddit_score`/`reddit_comments`）采集；`trend._discussion` 纳入新讨论量信号；迁移 `0004_reddit_comments` 补充约束；单测/集成测试 | `arxiv_citations` 等其余信号未实现；Reddit 公共端点限流需上线前复核 | ✅ 关闭 | 验收：`test_external_signals.py`、`test_phase2_db.py::test_capture_external_signals_huggingface_and_reddit`；详见 `docs/changes/013-external-signals-expansion.md` | FR-TRD-02 |
| TD-D23 | 知识冲突判定覆盖面有限 | **✅ 已关闭（2026-12-20）**：精确同标题未命中时，按同实体/主题 active 条目向量相似（≥0.82）召回候选，再由中档 LLM 判定矛盾；命中则双方 `disputed` 并写 `conflict_recall` 审计；Embedding/LLM 不可用保守不判冲突；保留 `reviews` 人工复核入口 | 跨语言与真实数据阈值效果待评估 | ✅ 关闭 | 验收：`test_knowledge_conflict_db.py`（矛盾判定 + LLM 不可用保守策略）；详见 `docs/changes/014-knowledge-conflict-recall.md` | FR-KB-04、TD-01 |
| TD-D24 | 订阅「重大变化 → 自动更新知识条目」通道 | **✅ 已关闭（2026-12-20）**：`match_and_notify` 新通知创建时注入回调投递 `knowledge.reconcile_targets`（`trigger_type=subscription`）；Knowledge Agent `reconcile` 定向模式对命中文档幂等入库、仅对目标实体/主题范围内过期条目置 `outdated` 并做实体归一，写 `reconcile_targets` 审计步骤；`notifications` 仍无 payload/type 列（按需再评估） | 通知 payload 持久化与用户级静音仍为后续评估项 | ✅ 关闭 | 验收：`test_orchestrator.py`、`test_phase3_db.py`、`test_reconcile_targets_db.py` 通过；333 passed；详见 `docs/changes/011-subscription-targeted-reconcile.md` | FR-SUB-03、FR-KB-04 |
| TD-D25 | 政策信源 HTML 解析质量与编码未经样本校准 | **✅ 已关闭（2026-12-17）**：EU AI Act / NIST / 网信办各保存最小 HTML 样本并单测；站点选择器覆盖标题粒度（`title_strip`）、正文容器与链接白名单；编码兜底优先 `<meta charset>` 并把 gb2312/gbk 提升 gb18030（CAC 样本按 GB18030 断言中文标题不乱码）；EU/NIST query 分页与 CAC `index_{page}.htm` 路径分页均验证 | 真实站点改版仍需按健康检查结构指纹更新选择器 | ✅ 关闭 | 验收：`test_source_fixtures.py::test_html_fixtures_parse`（EU/NIST）、`test_cac_gbk_encoding_title_and_pagination`（GBK + 分页 5 条） | FR-COL-02、FR-COL-05 |
| TD-D26 | 默认初始化账号使用弱密码（123456） | **✅ 已关闭（2026-12-17）**：`schema.sql` 与 Alembic `0002_seed_default_users` 不再写死弱密码（生产 `APP_ENV=production` 跳过种子）；`seed_users.py` / `create_user.py` 新增 `--random`（随机强密码仅打印一次）与 `--allow-weak`；`seed_default_users`/`upsert_user` 在生产拒绝弱密码、纯数字与短密码；`security_checks` 检查 `BOOTSTRAP_*` 与实库默认账号，`security_check.py` 可离线核验 | 本地开发库仍保留 admin/user001 的 123456（安全检查标记 warning，便于验收） | ✅ 关闭 | 验收：`test_password_policy.py` 7 例（开发默认/生产拒绝/强密码创建/显式覆盖/弱密码拦截）；实库 `security_check.py` 正确告警两个默认账号；生产启动配置错误会拒绝启动 | NFR-SEC-01、NFR-SEC-02 |

## 3. 规划级风险跟踪

| 风险 | 影响 | 可能性 | 现有缓解 | 残余风险 / 后续动作 |
|---|---|---|---|---|
| 信源改版 / RSS 失效 | 采集中断、漏资讯 | 高 | robots/限速/失败停用；健康检查结构指纹对比；每源验收样本与站点选择器（TD-17 关闭） | 选择器仍需随改版维护，结构变化在下次健康检查告警 |
| 抓取合规（robots/版权/限速） | 法律与封禁 | 中 | robots 强制校验、UA、默认不存全文、付费墙不接入；快照按保留期清理（TD-D11 已关闭） | 需在上线前做合规复核 |
| LLM 幻觉 | 摘要/知识/报告不忠实 | 中 | 要点证据逐字校验；低分不深度分析；趋势结论 `[article_id]` 校验、知识条目强制 citation、报告引用编号校验；Reviewer 规则通道 + LLM 逐句 `fact_check`（失败降级不阻断）；知识冲突向量召回 + LLM 判定（TD-D23 已关闭） | 评估集无人工金标（TD-10） |
| 成本超预算 | 运营成本失控 | 中 | 小模型粗筛、模型路由、token/步数预算、`agent_runs` 计量；Langfuse Trace/Token 已接入；**2026-12-17 单价表与 `cost_usd` 已落地**（`/meta/pricing`、`cost_details`） | 单价未配置时成本为 0、单篇预算非硬中断（TD-D04）；单篇 ≤0.2 元目标待真实样本核算 |
| 中文检索效果 | 关键词召回低 | 高 | jieba 写入 `tsv`；tsquery OR + 停用词；RRF 融合与检索评估 v1 已上线 | 同义词/词干与中文评测样本不足（TD-D09） |
| 更换 Embedding 模型 | 停机/数据不一致 | 低 | 1024 维统一、`embedding_model` 字段、`reindex_embeddings.py` 重建脚本（2026-12-16）、本地 ONNX 不依赖外部服务 | 换维度仍需迁移 `vector(1024)` 字段并重建 HNSW 索引（脚本未自动改表结构） |
| 外部 API 限速/不可用 | 信号缺失 | 中 | GitHub Token、退避重试；Trend Agent 外部信号采集与指标/信号已上线（TD-11 已关闭）；HF/Reddit 已接入（TD-D22 已关闭） | Reddit 公共端点限流；其余信号类型未接 |
| 事件聚类阈值不准 | 趋势失真 | 中 | Knowledge Agent 事件聚类/归并已上线（余弦 0.85 + 标题/实体重叠，T1 优先 canonical）；`scripts/calibrate_thresholds.py` 可按事件样本扫描阈值（balanced accuracy） | 初始阈值仍为默认值，需人工确认校准报告后调整；无人工合并/拆分入口 |
| 政策/更多信源合规不确定 | 三期范围波动 | 中 | 分批健康检查 + 合规评审后再接入；政策 3 源 + 第四批 7 源（2026-12-20）均健康通过并配置 fixtures | VentureBeat AI 429 暂缓；更多信源仍按批推进（TD-14 余项） |
| 订阅推送打扰 / 重复通知 | 用户信任下降 | 中 | frequency 闸门（realtime/24h/7d）+ `(subscription_id, article_id)` 去重 + min_score 过滤（TD-12 已关闭）；命中触发定向知识复核（TD-D24 已关闭） | 无用户级静音时段与退订统计；邮件失败仅记 failed（TD-12 余项） |
| 小团队排期风险 | 延期 | 中 | 分期交付、非核心后移 | 以 `PROGRESS.md` 与 RMT 跟踪，避免跨期堆积 |
| 本机代理 / 网络环境 | 本地模型调用 502 | 中 | Embedding 本地地址绕代理；冒烟脚本 | 本地 LLM 未覆盖（TD-D08） |
| CI 未实跑 | 合并质量无统一门禁 | 中 | 2026-12-17 已在 GitHub Actions 完整实跑通过（4 job success + 可选 LLM 冒烟 skipped，run 50058138820）；2026-12-22 已配置 `LLM_*` Secrets 并手动触发 `llm-smoke` 成功（run 50943342560，5 job 全部 success，三档 ok 3 / fail 0） | 真实模型 E2E 已按需可用；`smoke_analyst` 仍手工（TD-D14） |

## 4. 后续补全计划（按优先级）

### P0：一期 MVP 收尾（已完成）

- 混合检索/问答（TD-02/03）、日报/周报与引用（TD-04）、Reviewer 规则与人工审核（TD-05）、业务 API（TD-06）、前端核心页面（TD-07）均已完成，验收证据见 `PROGRESS.md` §3.1。
- 一期验收链路「采集 → 分析 → 入库 → 检索问答 → 每日简报」可跑通；引用可回溯；报告进入人工审核。

### P1：上线前质量与运维

1. Langfuse 余项：T-16 指标/信号 span 与 T-21~T-24 按需（TD-09；`cost_usd` 已随单价表落地）。（认证与 RBAC 已于 2026-12-17 关闭 TD-08；默认账号弱密码已关闭 TD-D26）
2. 评估集人工金标（TD-10）：2026-12-22 首批 64 条 `label_source=human` 已入库（标注人 userdodo3708，见 `docs/testing/test-cases/eval.md` §1）；继续按目标规模扩量并补 dedup 正例，达标后 CI 门禁切 `--label-source human`。~~每信源验收样本与 Playwright（TD-17）~~ → 2026-12-17 关闭。
3. ~~BERTopic 候选话题与事件归并阈值校准（TD-D21）、实体向量/LLM 合并（TD-D03）、L4 多 chunk 判重（TD-D01）~~ → 2026-12-17 全部关闭；阈值建议需用 `scripts/calibrate_thresholds.py` 在真实样本上复核后调整默认值。
4. ~~托管平台 CI 首跑观察与真实模型按需回归（TD-18）~~ → 已于 2026-12-17 关闭（4 job 实跑 success）；2026-12-22 完成 Secrets 配置与 `llm-smoke` 实跑（run `50943342560`，三档 `ok 3 / fail 0 / skipped 0`）。
5. ~~生产数据库认证（TD-D12）~~ → 已于 2026-12-17 关闭（生产 compose 覆盖 + 启动安全校验）。

### P2/P3：二期收尾与三期

1. ~~外部信号扩展（HF/Reddit）（TD-D22）、知识冲突召回增强（TD-D23）~~ → 2026-12-20 关闭；热度口径评审与 `arxiv_citations` 等其余信号仍待评估。
2. ~~专题报告与 LLM 编辑视角（TD-04）~~ → 2026-12-20 关闭（专题报告 + 专题编辑摘要）；日报/周报 LLM 编辑视角待评估。
3. ~~订阅侧「重大变化 → 知识更新」定向触发（TD-D24）~~ → 2026-12-20 关闭；通知 payload 持久化评估仍待评估。
4. ~~政策源解析质量与编码校准（TD-D25）~~ → 2026-12-17 关闭；第四批 7 源接入（TD-14 余项，2026-12-20）；更多信源（VentureBeat AI 429 暂缓）与 MCP 工具鉴权/限流（TD-15 余项）仍待推进。
5. 检索分词优化、长文索引、代理与恢复机制细化、token 级 SSE（TD-D08/09/10、TD-D06、TD-D17）；~~快照清理（TD-D11）~~ → 2026-12-20 关闭。

> 三期已完成项（TD-12~15 主体）已关闭，余项见上；阶段 3 结算见 `IMPLEMENTATION-PLAN.md` §1.8。

## 5. 关闭标准

- 功能类技术债：有可执行测试（单元/集成/真实模型冒烟之一或组合）+ 文档状态同步（`PROGRESS.md`、RMT）后关闭。
- 缺陷类技术债：注明复现条件、修复提交/文件位置、回归测试与验证命令。
- 风险类：风险消除或降至可接受，并在 `IMPLEMENTATION-PLAN.md` 更新应对措施。
- 不在本文件删除历史记录；关闭项保留编号与结论，便于追溯。
