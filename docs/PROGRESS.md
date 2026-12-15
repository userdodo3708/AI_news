# AI Radar 开发进度（PROGRESS）

> 最后更新：2026-12-15
> 说明：本文记录「已完成 / 进行中 / 下一步」与可核对的实测证据；需求级状态与代码映射以 `REQUIREMENT_TRACEABILITY_MATRIX.md` 为准，排期与审核清单见 `IMPLEMENTATION-PLAN.md`，遗留问题见 `TECHNICAL-DEBT.md`。
> 维护方式：每完成一个开发任务追加/更新对应条目，并在文末「更新记录」加一行；不在此重复设计细节。

## 1. 总体状态

| 阶段 | 状态 | 摘要 |
|---|---|---|
| 阶段 0：前置确认与工程地基 | ✅ 已完成（CI 实跑、前端容器构建 2 项受环境限制） | Q1~Q20 评审完成；27 张业务表 + Alembic 基线；15 个信源启用；Docker 后端服务运行；Next.js 脚手架构建通过；LLM/Embedding 冒烟 4/4 |
| 阶段 1：一期 MVP | 🟡 基本完成（Langfuse/认证待补） | Runtime、Orchestrator、LangGraph、Collector、Analyst、**混合检索与引用问答、日报/周报、Reviewer、业务 API、前端核心页面、评估集 v1** 已完成；Knowledge/Trend 属二期；Langfuse 埋点与认证未接入 |
| 阶段 2：二期 | ⬜ 未开始 | 事件聚类、趋势看板、周报深化、评估集扩展与 CI 回归 |
| 阶段 3：三期 | ⬜ 未开始 | 订阅推送、知识图谱页、政策信源、MCP 扩展 |

需求追踪矩阵当前计数（95 行）：**✅ 43 / 🟡 35 / ⬜ 17 / ⏸ 0**。

## 2. 里程碑完成情况

| 里程碑 | 状态 | 完成时间 | 证据 |
|---|---|---|---|
| 数据模型、schema 增补 S1~S10、Alembic 基线 | ✅ | 2026-12-14 | 27 表 / 5 个 `vector(1024)` / 3 个 HNSW；新库 `upgrade head` 与 `schema.sql` 一致；主库已 stamp |
| 15 个一期信源健康检查与种子 | ✅ | 2026-12-14 | 14 ok / 1 degraded（机器之心 JS 壳页）/ 0 blocked / 0 broken；`sources` 15 条全部启用 |
| Docker Compose 后端与前端脚手架 | ✅ | 2026-12-14 | postgres/redis/minio healthy；api/worker-orchestration/worker-collect/beat 运行；前端 `tsc` + `next build` 通过 |
| LLM / Embedding 连通性 | ✅ | 2026-12-15 复测 | `smoke_llm.py` 4/4：DeepSeek `deepseek-flash` ×3 + 本机 Ollama `bge-m3`（1024 维） |
| Runtime / Agent Loop / 工具权限 / 预算与步数 | ✅ | 2026-12-14 | `app/runtime/*`；`test_runtime_loop.py` |
| Orchestrator 意图识别与模板 DAG | ✅（模型回退已有） | 2026-12-14 | collect/analyze/trend/report/qa/track/composite 模板；`test_orchestrator.py` |
| LangGraph 编排、检查点、人工审核中断 | ✅（失败重跑为新线程） | 2026-12-14 | plan→execute→human_review→finalize；PostgresSaver；集成测试覆盖 approve/reject |
| Collector：RSS/HTML/GitHub API/signals-only、robots、限速、L1~L3、快照、失败停用 | ✅ | 2026-12-14 | 实测 run 5 + 到期派发 14 源 success；485 条 raw_documents / 18 重复 / 389 快照 |
| Celery 队列、Beat 调度、运行追踪 API + SSE | ✅ | 2026-12-14 | orchestration/collect 队列；`/api/v1/runs` 全套；SSE 实测 |
| **Analyst：粗筛→分析/证据校验/评分→分块向量化→L4→实体关系** | ✅ | 2026-12-15 | `app/agents/analyst.py`、`app/prompts/analyst.py`、`app/pipeline/{chunking,tokenizer,evidence}.py`；`test_analyst_utils.py`、`test_analyst_db.py` |
| Analyst 接入 Registry / Orchestrator / Celery analyze | ✅ | 2026-12-15 | run 17/23 由「分析待处理资讯，最多 3 条」生成 `analyst.analyze_batch` 并经 analyze 队列执行 |
| Vector 类型读写 + Embedding 客户端 + 对象存储下载 | ✅ | 2026-12-15 | `Vector(1024)` 双向读写；OpenAI 兼容 / TEI；本地地址绕代理；MinIO 快照读取 |
| 混合检索（关键词 + 向量 RRF）与 `/search` | ✅ | 2026-12-15 | `app/services/search.py`；tsquery OR + 停用词过滤 + 按文章去重；`test_phase1_utils.py`、`test_phase1_db.py` |
| 带引用问答 `/qa`（SSE 接口） | ✅ | 2026-12-15 | `app/agents/report.py`（qa）、`app/api/v1/search.py`；真实 LLM run 60 返回引用；当前 SSE 为整段 delta，非 token 级 |
| 日报/周报基础版 + 引用 | ✅ | 2026-12-15 | `app/agents/report.py`、`app/workers/tasks/report.py`（Beat 07:30）；run 61 生成 9 篇日报/9 引用并进入 `waiting_review` |
| Reviewer 规则校验与人工审核 | ✅ | 2026-12-15 | `app/agents/reviewer.py`、`app/api/v1/reviews.py`；引用/证据/去重检查，pending + 人工结论 |
| 业务 API（articles/sources/reports/reviews/search/qa） | ✅ | 2026-12-15 | `app/api/v1/*`；`test_phase1_db.py` 覆盖列表/详情/报告/待审核；CORS 已配置 |
| 前端核心页面 | ✅ | 2026-12-15 | 资讯流、文章详情、检索问答、报告列表/详情、信源、运行追踪、审核台；`tsc` + `next build` 通过（13 条路由），浏览器验证通过 |
| 评估集 v1（检索召回）与回归脚本 | ✅ | 2026-12-15 | `scripts/eval_regression.py`；9 条用例 Recall@5 = 100%（关键词通道） |
| Knowledge / Trend | ⬜ 二期 | — | 仍为 `PendingAgent`；事件聚类/主题/知识条目与趋势看板按二期推进 |
| Langfuse 埋点、认证与 RBAC | ⬜ 未开始 | — | 见 `TECHNICAL-DEBT.md` TD-08/TD-09 |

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

累计数据库状态（2026-12-15 对齐核对实测）：`raw_documents` 591（Beat 持续采集增长）、`articles` 9（全部 analyzed）、`article_chunks` 32（全部有 embedding）、`entities` 45、`article_entities` 47、`entity_relations` 26、`eval_cases` 9 / `eval_results` 9（keyword_only，Recall@5=1.0）、`agent_runs` 8 条（succeeded 6 / waiting_review 2，最大 id 74）、`sources` 15/15 启用。**注意**：`reports` / `report_citations` / `reviews` 当前均为 0 行——run 61（report_id 5）与 run 74（report_id 7）的 `agent_steps` 记录显示日报已生成且 Reviewer 两项检查 pass，但对应数据行已不在库中（应用代码无删除 reports 的逻辑，疑似历史清理/回归操作所致）；重新调用「生成每日简报」可复现，已登记 `TECHNICAL-DEBT.md` TD-D19。

> 环境说明：2026-12-15 晚些时候本机 Ollama 模型被清理且重新拉取失败，W4~W5 最终验证使用真实 LLM + 关键词检索降级（`vector_ok=false`）；向量检索与跨语言召回已在此前 run 29 与 DB 集成测试中验证。

### 3.1 阶段 1 W4~W5 实测

| 项 | 结果 |
|---|---|
| 日报链路 | run 61：`report.generate_report` 9 篇 / 9 引用 → Reviewer `citation_check` + `dedup_check` 全部 pass → run `waiting_review`；run 74 复跑生成 report_id 7。⚠️ 2026-12-15 对齐核对：当前 `reports`/`reviews` 表为空（步骤记录仍在），API `/reports` 返回空列表，见 TD-D19 |
| 问答链路 | run 60：真实 DeepSeek 回答 "Beyond Recall" 问题，返回 2 条引用（article 28），token 735/258 |
| 检索 API | 关键词查询 "agent memory benchmark" 命中 article 28；RRF 融合与按文章去重生效 |
| 前端 | 资讯流 9 行、文章详情摘要/证据、混合检索 10 条结果、报告/信源/运行/审核页面构建与浏览器验证通过 |
| 评估回归 | `eval_regression.py --seed --limit 9`：Recall@5 = 100%（关键词通道） |

## 4. 测试与质量门禁

| 项 | 状态 | 说明 |
|---|---|---|
| 单元测试 | ✅ 120 passed | `backend/.venv/Scripts/python.exe -m pytest -q` |
| DB 集成测试 | ✅ 7 passed | `RUN_DB_TESTS=1` + `DATABASE_URL=...localhost...` |
| 代码检查 | ✅ | `ruff check app scripts tests` |
| 前端 | ✅ | `npm run typecheck` + `npm run build`（15 条路由） |
| LLM/Embedding 冒烟 | ✅（历史）4/4 | `scripts/smoke_llm.py`；当前本机 bge-m3 缺失，Embedding 会降级 |
| 真实模型 E2E | ✅ 手工 | `scripts/smoke_analyst.py`、`scripts/eval_regression.py`；尚未纳入 CI |
| CI | 🟡 配置就绪未实跑 | 目录非 git 仓库/无远端 |

## 5. 下一步

1. **Observability**：接入 Langfuse（T-01~T-24 必填项）与 `langfuse_trace_id`。
2. **认证与 RBAC**：`/auth/login`、`/auth/refresh`、`/me`，保护写接口与审核/发布操作。
3. **二期 Knowledge Agent**：事件聚类/归并、`article_topics`、实体归一强化、`knowledge_items` 四状态与待证实拦截。
4. **二期 Trend Agent**：外部信号、每日指标、趋势信号与证据解读。
5. **补强项**：LLM 语义事实核查、真正 token 级 SSE、每信源验收样本、CI 实跑与真实模型按需回归。

详细拆分、验收标准与优先级见 `TECHNICAL-DEBT.md`。

## 6. 更新记录

| 日期 | 变更 |
|---|---|
| 2026-12-14 | 阶段 0 收尾：数据库/Alembic、15 信源、Docker、前端脚手架、冒烟脚本、CI 配置 |
| 2026-12-14 | 一期 Runtime/Orchestrator/LangGraph/Collector/Celery/运行追踪 API 完成并实测 |
| 2026-12-15 | Analyst 分析流水线完成：Vector/Embedding/分块/证据/评分/L4/实体关系；真实模型 4 篇实测与检索验证；110 单元 + 6 DB 测试通过 |
| 2026-12-15 | 阶段 1 W4~W5 完成：混合检索 + 引用问答、日报/周报、Reviewer、业务 API、前端核心页面、评估集 v1；120 单元 + 7 DB 测试通过；报告 run 61、问答 run 60、浏览器验证 |
| 2026-12-15 | 文档拆分：本文件建立；`IMPLEMENTATION-PLAN.md` 承接排期/风险/审核清单；`TECHNICAL-DEBT.md` 建立 |
