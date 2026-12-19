# 002 一期 MVP（phase1-mvp）

- 状态：✅ 已完成（核心范围）
- 日期：2026-12-14 ~ 2026-12-15
- 关联：`plans/archive/phase-01-mvp.md`、`docs/requirements/v1.0.md`、`docs/changes/001-analyst-pipeline.md`

## Proposal

实现一期 MVP：Runtime 与编排底座、Collector 15 信源、Analyst 分析评分、混合检索与带引用问答、每日简报、Reviewer、业务 API、前端核心页面、评估集 v1。

## Design

- Runtime（`app/runtime`）：Agent Loop、工具白名单、预算/步数、重试、上下文压缩、`agent_steps` 审计、Langfuse。
- Graph（`app/graph`）：LangGraph `plan → execute → human_review → finalize`、PostgresSaver、人工中断。
- Agents：Orchestrator（模板优先 + 模型回退）、Collector、Analyst、Report、Reviewer。
- 采集：适配器（rss/html/github_api/playwright/signals_only）、robots/限速、L1~L3、快照、失败停用。
- 分析：粗筛→深度分析→证据校验→`scoring_v1`→分块向量化→L4→实体关系。
- 检索：关键词 tsquery + 向量 RRF，降级关键词；问答带引用。
- 报告：日报 + `report_citations` + Reviewer `citation_check`/`dedup_check`。
- 前端：资讯流/详情、问答、报告、信源、运行追踪、审核台。

## Tasks

| 任务 | 状态 |
|---|---|
| Runtime/Orchestrator/LangGraph/Celery/运行追踪 API | ✅ |
| Collector 适配器、15 信源接入、去重、快照、失败停用 | ✅ |
| Analyst 流水线、Embedding、分块、评分、L4、实体关系 | ✅ |
| 混合检索、`/qa`、日报/周报基础版、Reviewer | ✅ |
| 业务 API 与前端核心页面 | ✅ |
| 评估集 v1 与 `eval_regression.py` | ✅ |

## Test Plan / 结果

- 单元 + DB 集成测试随里程碑增长；一期结束时 120 单元 + 7 DB。
- 实测：run 29 分析 4 篇（证据编造丢弃 4 条）；run 60 问答引用；run 61/81 日报 9 引用 + Reviewer pass；评估五类基线指标记录于 `docs/testing/test-cases/eval.md`。
- 前端 13 路由构建通过；浏览器验证。

## 遗留

- 失败节点按新线程重跑（TD-D06）；认证/RBAC 与 `cost_usd` 由 005/006 补齐；人工金标待补。
