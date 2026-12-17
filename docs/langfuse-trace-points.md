# Langfuse 轨迹埋点规范（T-01~T-24）

- 状态：**✅ 已审核通过（2026-12-14，全部采纳）**，已并入 `DEVELOPMENT_PLAN.md` §6.9 作为正式埋点规范（对应 `docs/review-decisions.md` Q19）
- 日期：2026-12-14
- 依据：`CLAUDE.md`【项目约束】「项目关键节点进行轨迹埋点，先列出符合langfus评估的轨迹位置信息进行人工审核，符合条件后并入项目规范」
- 关联：`DEVELOPMENT_PLAN.md` §6.8、§6.9、§12；`schema.sql`（`agent_runs.langfuse_trace_id`、`agent_steps`、`reviews`、`eval_results`）；需求追踪矩阵 `NFR-OBS-01`、`NFR-OBS-02`、`NFR-OBS-03`

> 使用说明：
> 1. 下表 T-01~T-24 为**已审核通过的正式埋点规范**（`DEVELOPMENT_PLAN.md` §6.9 的规范附件），随对应里程碑实现与验收。
> 2. 级别含义：**必填**（17 项）——对应里程碑必须实现并通过验收；**建议**（6 项）——随对应里程碑实现，可按资源抽样；**可选**（1 项）——按需采样实现。
> 3. 编号 `T-xx` 固定不变，便于需求追踪矩阵 `NFR-OBS-*` 与 `DEVELOPMENT_PLAN.md` §6.9 引用。新增/修改关键节点或埋点字段时更新本文件并重新提交审核。

## 一、Langfuse 对象与命名约定（已审核）

| 项 | 草案 |
|---|---|
| 对象类型 | `trace`（一次 `agent_run`）、`span`（节点 / 工具调用 / 处理阶段）、`generation`（单次 LLM 调用）、`event`（瞬时标记：去重命中、预算耗尽、信源停用等）、`score`（质量评分回写） |
| trace 命名 | `run:{run_id}:{intent}`，如 `run:1234:composite` |
| span 命名 | `{agent}.{action}`，如 `collector.crawl_source`、`analyst.deep_analysis` |
| generation 命名 | `{agent}.{task}`，如 `analyst.summarize`、`report.weekly`、`qa.answer` |
| 通用 metadata | `run_id`、`step_no`、`agent_name`、`model_version`、`prompt_version`、`scoring_version` / `heat_formula_version` / `detector_version`（涉及者） |
| 通用观测字段 | `tokens_in`、`tokens_out`、`cost_usd`、`latency_ms`、`status`（与 `agent_steps` 同口径） |
| 关联键 | `agent_runs.langfuse_trace_id` 写入根 trace id；每条 `agent_steps` 通过 metadata 中的 `step_no` + `run_id` 与 span/generation 对应 |
| 脱敏 | 不记录 API Key、Cookie、鉴权头、完整响应头；正文只保留必要片段并控制长度（遵守 Q16 快照边界）；用户标识只记录 `user_id` |
| 采样 | 一期默认全量记录 Agent 运行与 LLM 调用；高频只读检索类 span 可抽样（比例待审核） |

## 二、候选轨迹位置

### A. Agent 运行骨架

| 编号 | 埋点位置（模块 / 节点 / 函数） | Langfuse 对象 | 触发时机 | 建议记录字段 | 关联需求 | 评估 / 观测用途 | 建议级别 |
|---|---|---|---|---|---|---|---|
| T-01 | Runtime 任务入口 `execute_agent_run(run_id)` | trace（根） | 任务开始创建，任务终态时结束并写 metadata | `run_id`、`trigger_type`、`intent`、`goal`（截断）、`token_budget`、`max_steps`、`tokens_used`、`cost_usd`、终态 `status`、`error` | FR-RUN-01、NFR-OBS-01 | 全链路追踪；token/成本/时长总览；失败定位；回填 `agent_runs.langfuse_trace_id` | 必填 |
| T-02 | Orchestrator `plan` 节点 | span | 意图识别与 DAG 规划完成时 | `intent`、节点数、DAG 摘要、是否走模板、`token_budget`、`max_steps` | FR-RUN-01 | 规划正确性、模板命中率、规划耗时/成本 | 必填 |
| T-03 | Runtime Agent Loop 单步（工具调用前后） | span | 每次工具调用 | `agent_name`、`step_no`、`tool_name`、参数摘要（脱敏）、结果状态、`latency_ms`、错误信息 | NFR-ARC-03、NFR-OBS | 步数分布、工具失败率、上下文压缩触发情况 | 必填 |
| T-04 | LLM 路由客户端 `core/llm.py` 每次调用 | generation | 每次 LLM 请求 | 档位（small/medium/strong）、`provider`、`model`、`prompt_version`、`tokens_in/out`、`cost_usd`、`latency_ms`、重试次数、结构化输出校验是否通过 | NFR-COST-03、NFR-COST-04、NFR-OBS-01 | Token/成本按 Agent/任务统计；模型对比；失败与重试分析 | 必填 |
| T-05 | Runtime 预算/终止检查 | event | 预算耗尽、步数耗尽、连续错误、人工中断（`interrupt`） | 事件类型、已用 token/步数、上限值、所在节点 | NFR-COST、NFR-ARC-01 | 预算是否合理、异常终止原因分布 | 必填 |

### B. 采集（Collector）

| 编号 | 埋点位置 | Langfuse 对象 | 触发时机 | 建议记录字段 | 关联需求 | 评估 / 观测用途 | 建议级别 |
|---|---|---|---|---|---|---|---|
| T-06 | Collector `collect_source(source_id)` | span | 单个信源一次抓取（`crawl_run`）完成时 | `source_id`、`source_key`、`credibility_tier`、`fetch_method`、`crawl_run_id`、`status`、`items_found`、`items_new`、`http_status`、失败原因、是否触发自动停用 | FR-COL-01、FR-COL-05、NFR-COMP-01 | 单源成功率、延迟、失败原因趋势；结构变化告警的证据链 | 必填 |
| T-07 | 去重流水线 L1~L4 | event | 文章被判定为重复时（或每批处理汇总一次） | 命中的去重层级（url_hash / content_hash / simhash / vector）、相似度值、主文章 id、耗时 | FR-COL-03 | 各级去重命中分布；阈值调整依据（`dedup` 评估） | 建议 |

### C. 内容理解与分析（Analyst）

| 编号 | 埋点位置 | Langfuse 对象 | 触发时机 | 建议记录字段 | 关联需求 | 评估 / 观测用途 | 建议级别 |
|---|---|---|---|---|---|---|---|
| T-08 | Analyst 粗筛调用 | generation | 每篇候选文章粗筛 | `raw_document_id`、`is_ai_relevant`、`quality_hint`、`routed_to_deep_analysis`、`model`、token | FR-ANA-04、NFR-COST-01、NFR-COST-03 | 粗筛拦截率、误杀抽查、小模型成本 | 必填 |
| T-09 | Analyst 深度分析（分类 / 摘要 / 要点 / 评分） | generation ×N（或按任务拆 span） | 每篇进入深度分析的文章 | `article_id`、`category`、`summary`（或哈希+长度）、`key_points` 条数、`importance/novelty/credibility/final_score`、`decision`（reject/metadata_only/standard/featured）、`model_version`、`prompt_version`、`scoring_version` | FR-ANA-01、FR-ANA-02、FR-ANA-05 | **摘要忠实度（LLM-as-judge）**、分类准确率、评分与人标一致性；换模型/提示词后在线对比 | 必填 |
| T-10 | 证据片段校验（`key_points[].evidence` 子串/模糊定位） | span 或 event | 每篇文章分析完成时 | `article_id`、要点总数、校验通过数、被丢弃要点数及原因 | NFR-TRACE-02 | 证据可定位率、幻觉拦截情况 | 必填 |
| T-11 | 实体与关系抽取 | generation | 每篇高分文章 | `article_id`、实体数（按类型）、关系数、新实体/归并实体数、`prompt_version` | FR-ANA-03 | 实体抽取 F1 抽检（`entity_extraction` 评估）、关系准确率 | 建议 |

### D. 知识沉淀（Knowledge）

| 编号 | 埋点位置 | Langfuse 对象 | 触发时机 | 建议记录字段 | 关联需求 | 评估 / 观测用途 | 建议级别 |
|---|---|---|---|---|---|---|---|
| T-12 | 事件聚类 / 归并 | span | 单篇文章归入或新建事件时 | `article_id`、`event_id`、动作（created/merged）、最近邻相似度、实体/标题重叠度、`canonical_article_id` 是否变更 | FR-KB-02、NFR-TRACE-01 | 事件聚类质量（纯度/碎片化监控）、阈值校准；以事件计数的可信度 | 必填 |
| T-13 | 知识条目写入（含待证实规则） | span | 写入 `knowledge_items` 前 | `knowledge_item_id`、`kind`、`status`、引用文章数、是否因仅 T3/T4 来源被拦截（`verification_status='unverified'`） | FR-KB-03、FR-KB-05、NFR-TRACE-03 | 知识沉淀量与拦截率；待证实规则执行审计 | 必填 |
| T-14 | 知识冲突 / 时效判定 | generation + span | 新旧知识冲突或过期状态变更时 | 新旧条目 id、判定（superseded/disputed/outdated）、理由摘要、`prompt_version` | FR-KB-04 | 冲突判定准确率抽检、状态流转审计 | 必填 |

### E. 质量校验、趋势与产出

| 编号 | 埋点位置 | Langfuse 对象 | 触发时机 | 建议记录字段 | 关联需求 | 评估 / 观测用途 | 建议级别 |
|---|---|---|---|---|---|---|---|
| T-15 | Reviewer `fact_check` / `citation_check` / `dedup_check` | generation / span | 每次校验完成 | `target_type`、`target_id`、`check_type`、`verdict`、问题数、问题类型分布、`reviewer_type` | FR-QA-01、FR-QA-02、FR-QA-04 | 事实校验通过率、引用问题分布；Review 打回原因分析 | 必填 |
| T-16 | Trend 指标计算与信号检测 | span | 每日/每周批处理 | `metric_date`、`heat_formula_version`、`detector_version`、写入指标行数、各类型信号数、缺信号的分量（如 GitHub 不可用） | FR-TRD-01、FR-TRD-03、NFR-TRACE-04 | 批处理耗时与失败定位；公式/检测器版本切换影响对比 | 建议 |
| T-17 | Trend 趋势解读 | generation | 生成 `trend_signals.explanation` | `trend_type`、`topic_id/entity_id`、`strength`、`evidence` 数量、`prompt_version` | FR-TRD-04 | 解读是否附证据、无出处判断拦截率 | 必填 |
| T-18 | Report 生成与引用挂载 | generation + span | 报告生成完成、引用校验完成 | `report_id`、`report_type`、`period`、引用条数、悬空/不连续引用数、`model_version`、`prompt_version`、是否进入人工审核 | FR-RPT-01、FR-RPT-02、FR-RPT-03 | 引用正确率、报告生成成本；引用校验规则命中情况 | 必填 |
| T-19 | 检索问答 `/qa` 与混合检索 `/search` | span（检索）+ generation（回答） | 每次请求 | 查询（截断）、检索策略与 top-k、RRF 融合后分数分布、召回片段 id、回答引用 id、是否拒答（无足够证据）、token/成本 | FR-KB-06、FR-KB-07、NFR-PERF-01 | **问答引用正确率**（LLM-as-judge / 人工）、拒答率、检索命中率、延迟 | 必填（检索 span 可采样） |
| T-20 | 人工审核提交 `POST /reviews` | score + event | 人工抽检/审核结论写入 `reviews` 时 | 目标任务 trace/span id、`verdict`、`check_type`、`reviewer_id`；回写 Langfuse score（如 `human_faithfulness`、`human_citation_accuracy`、`human_importance_rank`） | FR-QA-03、NFR-QUAL-02 | 人工标注与自动评估/模型评分的一致性校准；抽检比例达标监控 | 必填 |

### F. 支撑能力（三期为主，可后置审核）

| 编号 | 埋点位置 | Langfuse 对象 | 触发时机 | 建议记录字段 | 关联需求 | 评估 / 观测用途 | 建议级别 |
|---|---|---|---|---|---|---|---|
| T-21 | 通知投递 `deliver_notifications()` | span | 每条通知投递 | `notification_id`、`subscription_id`、`channel`、`attempt_count`、`status`、失败原因 | FR-SUB-02 | 推送到达率、失败重试效果 | 建议 |
| T-22 | Celery 任务执行（通用装饰器） | span / event | 任务开始与结束（含幂等跳过、重试） | 任务名、队列、`agent_run_id`（如有）、第几次重试、是否幂等跳过、耗时 | NFR-ARC-05、NFR-REL-01 | 任务排队/执行时长、重试率、重复执行排查 | 建议 |
| T-23 | 评估回归 `scripts/eval_regression.py` | trace（独立）或 score 数据集 | 每次回归批次 | `model_version`、`prompt_version`、`task_type`、用例数、各指标值、与基线差值 | NFR-QUAL-01、NFR-QUAL-03 | 离线回归结果与在线 trace 评估口径对齐；版本对比 | 建议 |
| T-24 | 外部信号采集（GitHub / HN） | span | 每轮采集 | 来源类型、请求数、限速等待、成功/失败数、API 限速剩余 | FR-TRD-02 | 外部信号完整性、限流排查 | 可选（采样） |

## 三、与 Langfuse 评估（Evals）的对接映射（已审核）

| Langfuse 评估 / 评分 | 挂载的埋点 | 数据来源 | 指标定义（与 `DEVELOPMENT_PLAN.md` §12 对齐） |
|---|---|---|---|
| 摘要忠实度（LLM-as-judge） | T-09（必要时 T-10） | 摘要 + 要点 + 证据片段 + 对应原文证据 | 忠实度 ≥ 95%（幻觉率 ≤ 5%）；证据可定位率 100% |
| 引用正确率（规则 + LLM-as-judge） | T-15、T-18 | 报告正文 `[n]` + `report_citations` + 引用片段 | 问答/报告引用正确率 ≥ 95%；悬空引用 0 |
| 问答质量（LLM-as-judge） | T-19 | 问题 + 回答 + 召回片段 + 引用 | 引用正确率 ≥ 95%；无答案问题拒答率达标 |
| 人工标注（Score 回写） | T-20 | `reviews`（`reviewer_type='human'`） | 抽检 10 篇/日（Q17）；人工与自动评估一致率 |
| 成本 / Token / 延迟（Langfuse 内置） | T-01、T-04、T-19 | generation 用量字段 | 单篇成本 ≤ 0.2 元；流水线端到端 P95 ≤ 15 分钟 |
| 可靠性（Langfuse 内置 + 看板） | T-05、T-06、T-22 | span status / event | 单源采集成功率 ≥ 98%；任务失败率与重试率 |

**边界说明**：
- Langfuse 在线评估与 `eval_cases` / `eval_results` 离线回归**共用指标定义**，但数据分别存储，不互相替代；更换模型或提示词仍必须跑离线回归。
- 送入 LLM 评估器的 prompt 与返回结果会落入 Langfuse，需遵守 Q16 的正文合规边界（只送评估所需的最小片段）。

## 四、审核结论（2026-12-14）

- **总体审核结论：通过——全部采纳**。T-01~T-24 无调整、无驳回；命名约定（§一）与评估对接映射（§三）一并通过。
- 审核人：项目负责人（用户确认「全部采纳」）　日期：2026-12-14
- 决议记录：`docs/review-decisions.md` Q19；并入位置：`DEVELOPMENT_PLAN.md` §6.9

| 编号 | 结论 | 级别 | 调整意见 / 驳回原因 | 日期 |
|---|---|---|---|---|
| T-01 | 采纳 | 必填 | — | 2026-12-14 |
| T-02 | 采纳 | 必填 | — | 2026-12-14 |
| T-03 | 采纳 | 必填 | — | 2026-12-14 |
| T-04 | 采纳 | 必填 | — | 2026-12-14 |
| T-05 | 采纳 | 必填 | — | 2026-12-14 |
| T-06 | 采纳 | 必填 | — | 2026-12-14 |
| T-07 | 采纳 | 建议 | — | 2026-12-14 |
| T-08 | 采纳 | 必填 | — | 2026-12-14 |
| T-09 | 采纳 | 必填 | — | 2026-12-14 |
| T-10 | 采纳 | 必填 | — | 2026-12-14 |
| T-11 | 采纳 | 建议 | — | 2026-12-14 |
| T-12 | 采纳 | 必填 | — | 2026-12-14 |
| T-13 | 采纳 | 必填 | — | 2026-12-14 |
| T-14 | 采纳 | 必填 | — | 2026-12-14 |
| T-15 | 采纳 | 必填 | — | 2026-12-14 |
| T-16 | 采纳 | 建议 | — | 2026-12-14 |
| T-17 | 采纳 | 必填 | — | 2026-12-14 |
| T-18 | 采纳 | 必填 | — | 2026-12-14 |
| T-19 | 采纳 | 必填（检索 span 可采样） | — | 2026-12-14 |
| T-20 | 采纳 | 必填 | — | 2026-12-14 |
| T-21 | 采纳 | 建议 | — | 2026-12-14 |
| T-22 | 采纳 | 建议 | — | 2026-12-14 |
| T-23 | 采纳 | 建议 | — | 2026-12-14 |
| T-24 | 采纳 | 可选（采样） | — | 2026-12-14 |
| 命名约定（§一） | 采纳 | — | — | 2026-12-14 |
| 评估对接映射（§三） | 采纳 | — | — | 2026-12-14 |

## 五、已驳回 / 已并入记录

| 编号 | 结果 | 并入位置 | 日期 |
|---|---|---|---|
| T-01~T-24、§一命名约定、§三评估对接映射 | 全部采纳 | `DEVELOPMENT_PLAN.md` §6.9 | 2026-12-14 |

## 六、实施状态（2026-12-15，TD-09 部分完成）

实现位置：`backend/app/core/observability.py`（SDK 封装、no-op 降级、`trace_scope`、确定性 trace_id、截断与脱敏）、`backend/scripts/smoke_langfuse.py`、`backend/tests/unit/test_observability.py`。凭据：项目 `.env` 的 `LANGFUSE_HOST`（US cloud）/`PUBLIC_KEY`/`SECRET_KEY`（不入库）。

| 编号 | 状态 | 实现位置 / 验证 |
|---|---|---|
| T-01 运行根 trace | ✅ 已实现并真实上报验证 | `app/services/runs.py::_run_graph`（`run:{run_id}:{intent}`，metadata 含 run_id/trigger_type/intent/goal/token_budget/max_steps/tokens_used/cost_usd/status/error；写入 `agent_runs.langfuse_trace_id`）；`app/api/v1/search.py::_run_qa`（QA 根 trace）。已核验 run 88~91 |
| T-02 Orchestrator 规划 | ✅ 已实现并验证 | `app/graph/builder.py::plan_node`（`orchestrator.plan` span：intent/模板/nodes/token_budget/max_steps/requires_human_review） |
| T-03 Agent Loop 单步 | ✅ 已实现（单测） | `app/runtime/loop.py`（每次工具调用 `{agent}.{tool}` span：run_id/step_no/tool_name/status/latency_ms）；`test_observability.py` 覆盖 |
| T-04 LLM 调用 generation | ✅ 已实现并验证 | `app/core/llm.py::LLMClient.chat` 在 `trace_scope` 内自动创建 generation（档位/provider/model/prompt_version/usage/latency；错误 level=ERROR）；真实 QA run 90 `qa.answer` usage 510/253/763 |
| T-05 预算/终止/中断事件 | ✅ 已实现并验证 | `app/runtime/loop.py`（budget_exhausted / max_steps_exceeded，单测）；`app/graph/builder.py`（node_failed / budget_exhausted）；`app/services/runs.py`（human_review_interrupt，run 89/91 已核验） |
| T-06 单信源抓取 | ✅ 已实现并验证 | `app/collectors/service.py::collect_source`（`collector.crawl_source` span：source_id/seed_key/tier/fetch_method/crawl_run_id/status/items_found/items_new/auto_disabled/error；无作用域时自建 `ai-radar:collect:{source_id}:{crawl_run_id}` trace）；已核验 `crawl_run_id=191` |
| T-07 去重过滤（建议） | ✅ 已实现 | `app/collectors/service.py`（`collector.dedup` event：level=url_hash/content_hash/simhash、duplicate_of） |
| T-08 粗筛 generation | ✅ 已实现（单测） | `app/agents/analyst.py::_llm_json`（`analyst.screen`：is_ai_relevant/quality_hint/reason/routed_to_deep_analysis；`suppress_auto_generation` 避免与 T-04 重复计费）；真实 LLM 联调待复核（Embedding 已于 2026-12-16 切为本地 ONNX `D:/models/bge-m3`，可随时复验） |
| T-09 深度分析 generation | ✅ 已实现 | `analyst.analyze`：category/summary 预览/要点数/三项分数/final_score/decision/scoring_version/prompt_version；article_id 通过 raw_document_id→`raw_documents.raw_meta.analysis.article_id` 关联（生成时文章尚未落库） |
| T-10 证据片段校验 | ✅ 已实现 | `app/agents/analyst.py::_trace_evidence`（`analyst.evidence_check` span：article_id/total/passed/dropped/dropped_reasons） |
| T-11 实体关系抽取（建议） | ✅ 已实现 | `analyst.extract` generation：entity_count/relation_count/entity_types/predicates |
| T-12 事件聚类 | ✅ 已实现（2026-12-16） | `app/agents/knowledge.py`（`knowledge.event_cluster` span：articles/events_created/events_merged/unverified_events/merge_threshold/prompt_version） |
| T-13 主题归并 | ✅ 已实现（2026-12-16） | `knowledge.topic_assign` span：article_topics 数；主题由 tag 派生（origin=discovered） |
| T-14 知识条目写入 | ✅ 已实现（2026-12-16） | `knowledge.write_item` span：created/superseded/disputed/min_score/prompt_version；冲突判定 generation 记录在 `agent_steps`（`conflict_judge`） |
| T-15 Reviewer 校验 | ✅ 已实现并验证 | `app/agents/reviewer.py`（`reviewer.{check_type}` span：target_type/target_id/check_type/verdict/issue_count/reviewer_type）；run 89/91 已核验 citation_check、dedup_check；2026-12-16 新增 LLM `fact_check` |
| T-16 趋势指标（建议） | ✅ 已实现（2026-12-16） | `agent_steps` 记录 `trend.compute_daily_metrics`（topic_days/entity_days/formula）与 `trend.detect_signals`（信号数与类型分布） |
| T-17 趋势解读 | ✅ 已实现（2026-12-16） | `app/agents/trend.py`（`trend.explain` generation：signals/解释/usage/prompt_version；真实强模型验证含 `[article_id]` 证据） |
| T-18 报告生成与引用 | ✅ 已实现并验证 | `app/agents/report.py`（`report.generate_report` span：report_id/report_type/period/citations/articles/generation_method=template/requires_human_review；引用悬空数由随后 T-15 校验）；run 89/91 已核验 report_id 9 |
| T-19 检索问答 | ✅ 已实现并验证 | `app/services/search.py`（`search.hybrid` span：strategy/top_k/keyword_candidates/vector_candidates/vector_ok/top_results；`qa.response` span：refusal/citation_ids/tokens/model）、`app/agents/report.py::_qa`（qa 作用域 + `qa.answer` generation）；run 88/90 已核验 |
| T-20 人工审核回写 | ✅ 已实现（待真实样本验证） | `app/api/v1/reviews.py::_trace_human_review`（`human_review.submitted` event + `human_faithfulness`/`human_citation_accuracy` score，pass=1.0/needs_revision=0.5/fail=0.0） |
| T-21~T-24（建议/可选） | ⬜ 按需 | 通知投递 / Celery 任务装饰器 / 评估回归 / 外部信号采集后续按需实现 |

已知待完善：generation 的 `modelId` 字段未持久化（model 已在 metadata 记录）；T-08~T-11 的真实模型端到端联调待复核（Embedding 已于 2026-12-16 恢复为本地 ONNX `D:/models/bge-m3`，不再依赖本机 Ollama）；T-12~T-14、T-16、T-17 已在 2026-12-16 随 Knowledge/Trend 落地；`cost_usd` 已按单价表归集（2026-12-17）。

## 七、待审核新增埋点（2026-12-17，P1 质量基线）

> 按 `CLAUDE.md`【项目约束】「先列出符合 Langfuse 评估的轨迹位置信息进行人工审核，符合条件后并入项目规范」，以下为 P1 质量基线新增的候选埋点，**尚未并入正式 T 编号规范**；当前实现已上报，仅用于开发观测。

| 候选编号 | 位置 | 类型 | 触发 | 关键字段（已脱敏/截断） | 评估用途 | 状态 |
|---|---|---|---|---|---|---|
| C-01 | `knowledge.entity_merge` | span | 实体归一（含向量候选合并）完成时 | run_id、merged、vector_similarity、auto_similarity、llm_confirm、prompt_version | 监控实体合并数量/方式与阈值；异常合并审计 | ⏸ 待人工审核 |
| C-02 | `knowledge.topic_discover` | span | `knowledge.discover_topics` 完成时 | run_id、backend（bertopic/tfidf）、threshold、min_size、emerging 数 | 监控候选话题质量与 BERTopic 回退频率 | ⏸ 待人工审核 |

审核通过后：并入 §二 正式规范、分配 T-编号，并同步 `DEVELOPMENT_PLAN.md` §6.9 与 RTM `NFR-OBS-03`。
