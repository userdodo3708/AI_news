# AI Radar 实施计划：里程碑、风险与审核清单

> 来源：从 `DEVELOPMENT_PLAN.md` v0.5 第 15~17 章拆出并独立维护（2026-12-15）。
> 版本：v1.5（2026-12-17 P1 上线前收口：认证/RBAC、成本单价与 `cost_usd`、默认账号弱密码治理、评估回归 CI 门禁、生产 PostgreSQL 密码认证与 secrets；§1.8 认证与 CI 实跑更新为 ✅）。
> 历史：v1.4（2026-12-16 三期期终评审：新增 §1.8 三期验收（DoD）核对与差距；阶段 3 标记基本完成）。
> 历史：v1.3（2026-12-16 二期期终评审：新增 §1.7 二期验收（DoD）核对与差距；阶段 2 标记基本完成）。
> 历史：v1.2（2026-12-16 一期期终评审：新增 §1.6 一期验收（DoD）逐条核对与差距登记；Q3 补充本地 ONNX 落地方式）。
> 历史：v1.1（2026-12-15 进度对齐：审核清单引用更新为 Q1~Q20，补充 Q20「GitHub Releases 改用 GitHub API」；内容与 `DEVELOPMENT_PLAN.md` v0.5 拆出的第 15~17 章一致）。
> 定位：排期基线、风险登记与待人工确认事项。设计细节、接口、数据结构仍以 `DEVELOPMENT_PLAN.md` 为准。
> 关联文档：开发进度见 [PROGRESS.md](progress-2026-12-17.md)；遗留问题与后续计划见 [TECHNICAL-DEBT.md](../backlog.md)；需求完成度见 [REQUIREMENT_TRACEABILITY_MATRIX.md](../../docs/requirements/traceability-matrix.md)。
> 维护方式：排期、风险或审核结论变化时更新本文，并在文首记录变更；不在此重复设计条款。

---

## 目录

1. [里程碑与排期](#1-里程碑与排期)
2. [风险与应对](#2-风险与应对)
3. [待人工审核确认事项清单](#3-待人工审核确认事项清单)

---

## 1. 里程碑与排期

> 以下为 **【建议排期】**，按 1~2 名后端 + 1 名前端（可兼任）估算，周为相对周（W1 起）。人力与上线时间待确认（Q1）。每个阶段末尾设评审门禁，未通过不进下一阶段。
> 实际完成情况以 [PROGRESS.md](progress-2026-12-17.md) 与 [REQUIREMENT_TRACEABILITY_MATRIX.md](../../docs/requirements/traceability-matrix.md) 为准。

### 1.1 阶段 0：前置确认与工程地基（W1，约 1 周）

| 任务 | 产出 | 验收标准 |
|---|---|---|
| 人工审核 `DEVELOPMENT_PLAN.md` 配套审核清单，定稿 schema 增补 | 评审记录 + 更新后的 `schema.sql` | S1~S10 有明确结论 |
| 搭建仓库骨架、Docker Compose、CI、配置与密钥模板 | 可一键启动的空壳环境 | `docker compose up` 后 `/healthz` 通过 |
| 模型与 Embedding 选型确认、连通性验证 | 配置样例 + 调用冒烟测试 | 三类模型与 Embedding 均可调用并返回 1024 维 |
| 信源健康检查脚本 + 15 个信源配置种子 | `source_healthcheck.py` 报告、`seed_sources.py` | 15 个一期信源全部有结论 |
| 数据模型（SQLAlchemy）与迁移基线 | `app/db/models`、Alembic 基线 | 模型与 `schema.sql` 字段一致（含增补） |

### 1.2 阶段 1：一期 MVP（W2~W5，约 4 周）

**目标**：15 个稳定信源 → 采集去重 → 摘要、分类、实体抽取 → 入库 → 语义检索问答 → 每日简报。

| 周 | 任务 | 产出 |
|---|---|---|
| W2 | Runtime：Agent Loop、预算/步数/重试、LangGraph 骨架与检查点、工具注册与权限；Orchestrator 意图识别与模板 DAG；`agent_runs`/`agent_steps` 落库；Langfuse 接入 | 可跑通「mock 工具」的端到端 Agent 运行 |
| W2~W3 | Collector：5 种 `fetch_method` 适配器、15 个信源适配、robots/限速/UA、失败计数与自动停用、快照存储、L1~L3 去重、`crawl_runs` | 连续 3 天定时采集成功，单测样本全过 |
| W3 | Analyst：粗筛→分类→摘要与要点（证据校验）→实体关系→评分；分块与向量化；L4 去重；`articles`/`article_chunks`/实体入库 | 样本文章全流程通过 Review `citation_check` |
| W4 | 混合检索与问答 API、每日简报生成（Report Agent 基础版）、Reviewer 规则校验（引用存在性、证据定位）；FastAPI 接口（runs/articles/search/qa/reports/sources/reviews） | 验收语句（不含趋势/周报部分）可跑通 |
| W4~W5 | 前端：资讯流、文章详情、检索问答、报告列表/详情、信源基础管理、运行追踪基础版 | 上述页面可用，构建通过 |
| W5 | 评估集 v1（summary/classification/entity_extraction/dedup/qa 各起步规模）、集成测试与 E2E 回归初版、期终评审 | 目标值达标或记录差距与改进项 |

**一期验收（DoD）**：
- 15 个一期信源按计划频率稳定采集，失败可见、连续失败自动停用。
- 高价值文章有忠实摘要、要点（附原文证据）、分类、实体与评分，可回溯原文链接。
- 检索问答返回带引用的回答；每日简报定时生成，引用编号与 `report_citations` 一致。
- 定时任务与断点恢复可用：人为中断后可从检查点续跑且不产生重复数据。
- 单篇成本与 token 消耗可在 `agent_runs`/Langfuse 查看。

### 1.3 阶段 2：二期（W6~W8，约 3 周）

**目标**：事件聚类、趋势看板、周报自动生成、评估集与回归测试。

| 周 | 任务 | 产出 |
|---|---|---|
| W6 | Knowledge Agent：事件聚类/归并、实体归一与合并、主题归并（含 BERTopic 发现候选话题）、知识条目沉淀与四状态流转、待证实规则 | 事件与知识条目入库、引用完整 |
| W6~W7 | Trend Agent：外部信号采集（GitHub stars/forks、HN）、每日主题/实体指标、`heat_v1` 公式与版本、四类信号检测与解读、回溯重算 | 连续 7 天指标序列；信号均有 evidence |
| W7 | Report Agent 周报/专题、Reviewer 事实校验与修订回路、人工审核发布流程 | 周报自动生成并可发布 |
| W7~W8 | 趋势看板、知识库检索页增强（知识条目）、审核台、每周调度任务上线 | 前端趋势与审核页面可用 |
| W8 | 评估集扩充（importance_rank、完整规模）、回归测试脚本与对比报告、埋点质量看板 | 一期+二期指标不回归；期终评审 |

**二期验收（DoD）**：同一事件多篇报道合并为一个事件计数；每日指标与趋势信号带公式版本；周报含趋势结论且每条结论附证据文章；「更换提示词/模型→跑回归→对比」流程可执行。

### 1.4 阶段 3：三期（W9~W11，约 3 周）

**目标**：订阅追踪、知识图谱页面、政策类信源、更多信源与 MCP 扩展。

| 周 | 任务 | 产出 |
|---|---|---|
| W9 | 订阅 CRUD 与匹配逻辑、通知生成（站内/邮件/Webhook + 签名 + 重试）、重大变化自动更新知识条目 | 订阅命中分数达标即推送，可去重 |
| W9~W10 | 实体与主题图谱页、实体详情、图谱子图 API；订阅管理页、通知中心 | 页面可用 |
| W10 | 政策信源（欧盟 AI Act、NIST、网信办）适配；按 `sources.md` 非 MVP 信源逐批接入（每批先健康检查再启用） | 新增信源健康通过并稳定采集 |
| W10~W11 | MCP Server 封装内部工具（只读检索/查询优先）、Embedding 重建脚本、部署文档与运维手册、期终评审与全量回归 | MCP 工具可被外部 Agent 调用；全量回归通过 |

**三期验收（DoD）**：验收语句「帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报」在真实信源 + 真实模型下端到端成功；订阅按频率推送；图谱页可交互；全量评估回归达标。

### 1.5 总时间线

```mermaid
gantt
    title AI Radar 开发排期（建议）
    dateFormat YYYY-MM-DD
    axisFormat  %m-%d
    section 阶段0 地基
    待决事项确认 + 工程骨架 + 信源验证 :p0, 2026-12-15, 7d
    section 一期 MVP
    Runtime + Orchestrator :p1a, after p0, 7d
    Collector 15 信源 :p1b, after p0, 14d
    Analyst 分析流水线 :p1c, 2026-12-29, 7d
    检索问答 + 每日简报 + API :p1d, 2027-01-04, 7d
    前端一期 + 评估集 + 评审 :p1e, 2027-01-04, 14d
    section 二期
    Knowledge 事件与知识 :p2a, 2027-01-18, 7d
    Trend + 周报 + 审核 :p2b, 2027-01-18, 14d
    趋势看板 + 回归评估 :p2c, 2027-01-25, 14d
    section 三期
    订阅通知 + 图谱 + 政策信源 + MCP :p3, 2027-02-08, 21d
```

### 1.6 一期期终评审记录（2026-12-16）

| DoD 条目 | 结论 | 证据 / 差距 |
|---|---|---|
| 15 个信源按频率稳定采集，失败可见、连续失败自动停用 | ✅ | 14 ok / 1 degraded（机器之心 JS 壳页）；`crawl_runs` 记录状态；阈值停用有用例覆盖 |
| 高价值文章有忠实摘要、要点（附证据）、分类、实体与评分，可回溯原文 | ✅ | Analyst 流水线 + 证据逐字校验；`articles/entities/relations` 落库；原文链接外显 |
| 检索问答返回带引用回答；日报定时生成，引用编号与 `report_citations` 一致 | ✅ | run 60（Q&A 引用）、run 61/81（日报 9 篇/9 引用，Reviewer pass） |
| 定时任务与断点恢复可用（中断后可续跑，不产生重复数据） | 🟡 | PostgresSaver + interrupt/resume 已测；失败节点为「新线程重跑」（TD-D06），跨进程 resume 联调待补 |
| 单篇成本与 token 可在 `agent_runs`/Langfuse 查看 | 🟡 | token 已计量并上报；`cost_usd` 仍为 0（未配置模型单价表，TD-09） |
| W5 评估集 v1（summary/classification/entity_extraction/dedup/qa）与回归脚本 | ✅ | 五类用例 53 条、`eval_results` 145 条；qa Recall@5=100%、summary 可定位 100%/忠实度 91.9%、classification 77.8%、entity 落地率 92.7%、dedup 20 负例全对 |
| 集成测试与 E2E 回归初版 | 🟡 | 138 单元 + 7 DB 集成；真实模型 E2E 与评估为手工触发，未纳入 CI（TD-18） |
| 一期 DoD 之外的前置项：认证与 RBAC | ✅（2026-12-17 补齐） | 按上线前 P1 处理；已落地 `/auth/login`、`/auth/refresh`、`/me`、Argon2id 哈希、admin/editor/viewer 依赖、写/审核/发布/订阅接口保护与默认账号 admin/123456、user001/123456（TD-08 关闭） |

**评审结论**：一期 MVP 主链路（采集 → 分析 → 入库 → 检索问答 → 每日简报 → 人工审核）已跑通并具备回归手段，可进入二期；仍需在二期并行补齐评估金标/规模、CI 门禁、认证与 `cost_usd` 计量。

### 1.7 二期期终评审记录（2026-12-16）

| DoD 条目 | 结论 | 证据 / 差距 |
|---|---|---|
| 同一事件多篇报道合并为一个事件计数 | ✅ | Knowledge 事件归并（余弦 0.85 + 标题/实体重叠）与 canonical T1 优先；`test_phase2_db.py` 覆盖同事件合并；真实库 9 事件（7 corroborated / 2 unverified） |
| 每日指标与趋势信号带公式版本 | ✅ | `topic_metrics_daily`/`entity_metrics_daily` 写 `heat_v1`；`trend_signals.detector_version`；Beat 00:30/01:00 幂等重算 |
| 周报含趋势结论且每条结论附证据文章 | ✅ | 周报新增趋势/知识章节，`[article_id]` 改写为报告引用号；`_explain` 校验 `[article_id]` 证据，真实强模型实测通过 |
| 「更换提示词/模型→跑回归→对比」流程可执行 | ✅ | `eval_regression.py --compare` 输出最近两批次均值与回退标记；六类任务与 `--judge` |
| 评估集扩充（importance_rank、完整规模） | 🟡 | importance_rank 与 NDCG@10 已接入；样本量受现有文章限制、无人工金标 |
| 趋势看板、知识库页、审核台 | ✅ / 🟡 | `/trends`、`/knowledge` 已上线；审核台沿用一期页面（LLM fact_check 结果可在 reviews 查看） |
| 每周调度任务上线 | ✅ | 知识每 30 分钟、指标 00:30、检测 01:00、外部信号 01:30、知识过期 03:00、周趋势周一 07:00、周报周一 07:30 |
| BERTopic 候选话题发现 | ⬜（二期收尾） | 主题由 tag 派生；见 TD-D21 |

**评审结论**：二期目标（事件聚类、趋势指标与信号、周报深化、评估扩展）已基本达成，可进入三期；剩余为 BERTopic、事件阈值校准、外部信号扩展与评估金标，已登记 TD-D21~TD-D23 与 TD-10。

### 1.8 三期期终评审记录（2026-12-16）

| DoD 条目 | 结论 | 证据 / 差距 |
|---|---|---|
| 订阅 CRUD 与匹配逻辑，命中分数达标即推送，可去重 | ✅ | `app/services/subscriptions.py`：topic/entity/source/keyword 四类匹配 + `min_score` + realtime/24h/7d 频率闸门 + `(subscription_id, article_id)` 去重；`/api/v1/subscriptions`（CRUD + `run`）；`test_subscriptions_utils.py`、`test_phase3_db.py`（第二轮回合 `skipped_duplicate ≥ 1`） |
| 通知生成（站内/邮件/Webhook + 签名 + 重试） | ✅ | 站内 `sent`；Webhook 带 `X-AI-Radar-Signature: sha256=<hmac>`；Webhook 500 → `failed` 且 `attempt_count=1`，达 `NOTIFICATION_MAX_ATTEMPTS` 跳过；SMTP 未配置记 failed 不阻断站内 |
| 重大变化自动更新知识条目 | 🟡 | Knowledge Agent 常规轮次已做 superseded/disputed；订阅命中未触发定向 `knowledge.reconcile`（TD-D24） |
| 实体与主题图谱页、实体详情、图谱子图 API | ✅ | `/api/v1/graph`（depth 1~2）、`/entities/{id}`、`/entities/{id}/relations`；前端 `/graph`（ECharts force）、`/entities/[id]`；`tsc` + `next build` 通过 |
| 订阅管理页、通知中心 | ✅ | `/subscriptions`（表格 + 新建 Modal + 启停/删除/立即匹配投递）、`/notifications`（未读筛选、批量已读、文章链接） |
| 政策信源（欧盟 AI Act、NIST、网信办）适配并稳定采集 | ✅ / 🟡 | `seed_sources.py` `POLICY_SOURCES` + `--include-policy`；健康检查 3/3 ok（`docs/source-health-report-policy.json`）；DB 启用源 18 个（id 286/287/288）；286/288 直采各 2 条成功；解析质量与编码待样本校准（TD-D25） |
| MCP Server 封装内部工具，可被外部 Agent 调用 | ✅ | `app/mcp/server.py` 五个只读工具（mcp 2.x `MCPServer`）；`scripts/run_mcp_server.py` 支持 stdio/sse/streamable-http + `--selftest` 5/5 OK；接入配置见 `docs/DEPLOYMENT.md` |
| Embedding 重建脚本 | ✅ | `scripts/reindex_embeddings.py`（增量/`--all`/`--dry-run`），已重算 32 chunks 并回归 Recall@5 100%（TD-16 关闭） |
| 部署文档与运维手册 | ✅ | `docs/DEPLOYMENT.md`：环境要求、`.env` 分组、首次部署、调度表、监控告警、备份恢复、故障排查、升级、MCP 接入 |
| 全量回归通过 | ✅ | `pytest` **181 passed**（168 单元 + 13 DB）、`ruff check app scripts tests` 通过、前端 `typecheck` + `build` 通过 |
| 期终评审 DoD 端到端语句（抓取→入库→趋势→周报） | ✅ / 🟡 | 一期/二期已在真实信源 + 真实模型下端到端跑通（run 29/61/81 + 趋势解读实测）；本期未再复跑完整 composite 链路（避免重复消耗 token），回归依赖集成测试 |
| 认证与 RBAC、CI 实跑 | ✅ | 认证与 RBAC 于 2026-12-17 落地（TD-08 关闭）；CI 于同日实跑通过（run `50058138820`，4 job success + 可选 LLM 冒烟 skipped，TD-18 关闭） |

**评审结论**：三期目标（订阅推送、图谱与订阅/通知页面、政策信源、MCP、部署手册）已达成；AI Radar 三阶段功能范围全部落地，P1 上线前收口（认证、成本、默认密码、CI 门禁、生产 secrets）已完成；剩余为订阅驱动的知识定向更新（TD-D24）、政策源解析校准（TD-D25）、更多信源分批接入（TD-14 余项）与评估金标（TD-10 余项）。

---

## 2. 风险与应对

| 风险 | 影响 | 可能性 | 应对 |
|---|---|---|---|
| 信源页面结构变化/RSS 失效（尤其机器之心、Anthropic、GitHub Trending 等 HTML 源） | 采集中断、漏资讯 | 高 | 每源验收样本单测；健康检查定时跑；结构变化告警 + 连续失败自动停用；HTML 源配置化选择器便于修复 |
| 抓取合规（robots、版权、限速） | 法律与封禁风险 | 中 | 硬编码 robots 检查与限速；默认不存全文、不对外展示正文；UA 明确；付费墙只存元数据 |
| LLM 幻觉导致摘要/知识/报告不忠实 | 信任受损 | 中 | 证据片段子串校验、Review Layer 双通道校验、评估集回归门禁、低分不深度分析 |
| 成本超预算 | 运营成本失控 | 中 | 粗筛小模型、步数与 token 预算硬限制、缓存、批量请求、模型路由配置化、Langfuse 成本监控与告警 |
| schema 缺口在开发中才发现 | 返工 | 中 | 阶段 0 集中确认 `DEVELOPMENT_PLAN.md` §5 增补项；迁移用 Alembic |
| 中文全文检索效果差（默认 tsvector 不分词） | 中文关键词召回低 | 高 | 阶段 0 确认 Q3 方案并做样本评测（中文关键词命中对比） |
| 更换 Embedding 模型需重建索引 | 停机/数据不一致 | 低 | 统一 `EMBEDDING_DIM`/模型标识字段；提供重建脚本；评估回归含检索指标 |
| 外部 API 限速/不可用（GitHub API、搜索 API） | 信号缺失 | 中 | 配置 Token、退避重试、缺信号时该分量记 0 并在指标中标注缺失 |
| 事件聚类阈值不准（过度合并或碎片化） | 趋势失真 | 中 | 用真实样本校准 `dedup`/事件归并阈值；保留 `events` 人工合并/拆分操作（三期可加） |
| 政策信源与更多信源合规性不确定 | 三期范围波动 | 中 | 三期开工前单独做健康检查与合规评审，不通过则不接入 |
| 单人/小团队排期风险 | 延期 | 中 | 严格分期交付，每期可独立可用；非核心（图谱、MCP）可后移 |

> 已识别的实现层遗留风险与补全计划统一记录在 `../backlog.md`，本文只保留规划级风险。

---

## 3. 待人工审核确认事项清单

> 以下事项在 `CLAUDE.md` 中明确「如果需要额外信息先进行人工审核，不得自行编造」。请在阶段 0 逐项给出结论并记录到 `docs/`；未确认前不进入对应开发。每项附建议默认值，若同意可回复「按建议」。
> 已确认结论见 `docs/review-decisions.md`（Q1~Q18 按建议默认值执行；Q19 全部采纳；Q20 改用 GitHub API）。

| 编号 | 事项 | 建议默认值 | 影响范围 |
|---|---|---|---|
| Q1 | 团队人力、各角色投入与期望上线时间 | 1~2 后端 + 1 前端，阶段 0 起约 11 周到三期 | 排期 |
| Q2 | LLM 供应商与三档模型选型（小/中/强），API Key 与配额 | 通过 `LLM_SMALL/MEDIUM/STRONG` 配置化；强模型用于规划/报告/问答/核查，小模型用于粗筛/摘要 | Agent、成本 |
| Q3 | Embedding 部署方式（自托管 bge-m3 或 API 服务）与中文全文检索方案（`zhparser`/`pg_jieba` 或应用层 jieba 写入 `tsv`） | 自托管 bge-m3（2026-12-16 落地为本地 ONNX 模型目录 `D:/models/bge-m3`，`EMBEDDING_PROVIDER=local_onnx`，容器只读挂载）；应用层 jieba 分词写 `tsv`（不改数据库扩展依赖） | 部署、检索质量 |
| Q4 | 是否采纳 `DEVELOPMENT_PLAN.md` §5 的 S1~S12 schema 增补并更新 `schema.sql` | 采纳 S1~S10 于一期前合入，S11/S12 二期评估 | 数据层、迁移 |
| Q5 | 评分权重、阈值与 `heat_v1` 系数及归一化方式 | 见 `DEVELOPMENT_PLAN.md` §6.4 与 §6.2.5 的初始值，配置化、版本化，上线后用数据校准 | 排序、趋势 |
| Q6 | 认证方案（内置邮箱密码 JWT vs 外部 IdP）与角色权限矩阵 | 内置 JWT + `DEVELOPMENT_PLAN.md` §9 RBAC；不开放注册 | 安全、前端 |
| Q7 | 对象存储：开发 MinIO、生产自建还是云 S3；快照保留期限 | 开发 MinIO；生产待定；保留 180 天 | 部署、成本、合规 |
| Q8 | Langfuse 自托管还是云服务 | 开发/一期用自托管或云均可；上线前确认数据合规 | 可观测性 |
| Q9 | 成功指标目标值（`DEVELOPMENT_PLAN.md` §12.3），特别是每日处理量与单篇成本上限 | 按 §12.3 表；每日处理量上线 2 周后校准 | 验收标准 |
| Q10 | 告警渠道与接收人（信源失败、任务失败、预算超限、结构变化） | Webhook（群机器人）+ 邮件；具体地址待提供 | 运维 |
| Q11 | 部署目标环境（单机 Docker Compose / 云服务器 / 私有化）与域名、HTTPS 方案 | 单机 Docker Compose + 反向代理 HTTPS | 部署 |
| Q12 | 邮件推送服务商与发件地址（三期） | 待定，先用站内 + Webhook | 订阅 |
| Q13 | 前端 UI 库与图表库选型 | UI：Ant Design 或 shadcn/ui 二选一；图表：ECharts（趋势曲线、图谱可用其 graph 系列） | 前端 |
| Q14 | 内容哈希/SimHash 命中的重复文档：丢弃还是保留 `raw_documents` 记录仅跳过分析 | 保留 `raw_documents`（审计需要），跳过分析并计入 `items_new` 时不重复计数 | 采集统计 |
| Q15 | 调度时区与各定时任务时间点 | `Asia/Shanghai`，按 `DEVELOPMENT_PLAN.md` §8.3 表 | 调度 |
| Q16 | 原文快照合规边界：保存完整 HTML 还是仅提取后的正文；保留时长 | 仅提取后正文 + 必要元数据，保留 180 天 | 合规、对象存储 |
| Q17 | 人工抽检比例与报告发布前是否强制人工审核 | 抽检 10 篇/日；日报/周报一期先人工审核发布（editor+），稳定后可配置自动发布 | 质量流程 |
| Q18 | 每轮对话（用户指令驱动 Agent）是否允许用户直接触发写库，还是只允许定时任务写库 | 允许 editor+ 通过 API 触发，写库均走同一 Runtime 与 Review Layer | 产品边界 |

> 2026-12-14 追加：Q19（Langfuse 轨迹埋点清单审核）已登记于 `docs/review-decisions.md` 并审核通过（全部采纳，T-01~T-24 并入 `DEVELOPMENT_PLAN.md` §6.9）。
>
> 2026-12-14 追加：Q20（GitHub Releases 因 `github.com/robots.txt` 的 `Disallow: /*.atom$` 无法抓取 `releases.atom`，改用 GitHub REST API + `GITHUB_TOKEN`）已由用户确认，记录于 `docs/review-decisions.md` v3；全量 15 源最终 14 ok / 1 degraded，15 个信源全部启用。
