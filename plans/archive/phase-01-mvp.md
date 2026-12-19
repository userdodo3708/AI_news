# 阶段 1：一期 MVP（已归档）

- 状态：✅ 核心完成（2026-12-15；认证与 RBAC 于 2026-12-17 补齐）
- 对应版本需求：[v1.0.md](../../docs/requirements/v1.0.md)
- 原始依据：[implementation-plan-v1.5.md](implementation-plan-v1.5.md) §1.2、§1.6 一期期终评审
- 变更记录：[`changes/completed/002-phase1-mvp/`](../../changes/completed/002-phase1-mvp/README.md)

## 目标

15 个稳定信源 → 采集去重 → 摘要、分类、实体抽取 → 入库 → 语义检索问答 → 每日简报。

## 实际交付

- Runtime：Agent Loop、工具白名单、预算与步数、重试、上下文压缩、`agent_steps`、Langfuse。
- Orchestrator：意图识别、模板 DAG、参数提取；LangGraph `plan → execute → human_review → finalize` + PostgresSaver。
- Collector：RSS/HTML/GitHub API/Playwright/signals-only、robots、限速、失败停用、快照、L1~L3 去重、`crawl_runs`。
- Analyst：粗筛 → 深度分析 → 证据校验 → 评分 → 分块向量化 → L4 → 实体关系。
- 检索与问答：关键词 + 向量 RRF，带引用问答（SSE 整段 delta）。
- Report/Reviewer：日报、引用、规则校验、人工审核。
- API：`/runs`、`/articles`、`/sources`、`/reports`、`/reviews`、`/search`、`/qa`、`/auth/*`、`/me`。
- 前端：资讯流/详情、问答、报告、信源、运行追踪、审核台、登录。
- 评估集 v1 与 `eval_regression.py`。
- 认证与 RBAC（P1 补齐）。

## 验收结论

一期 DoD 主链路全部通过；遗留：失败节点按新线程重跑（TD-D06）、人工金标与 CI 真实模型冒烟（后续处理）。详见 `plans/archive/progress-2026-12-17.md` §2 与 `docs/requirements/v1.0.md`。
