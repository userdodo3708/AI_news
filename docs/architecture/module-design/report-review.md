# 模块设计：Report Agent 与 Review Layer

> 代码：`backend/app/agents/report.py`、`backend/app/agents/reviewer.py`、`backend/app/services/{interpretation,recommendations}.py`、`backend/app/prompts/report.py`、`backend/app/api/v1/{reports,reviews}.py`。

## 1. Report Agent 动作

| action | 说明 |
|---|---|
| `daily_report` | 选取当期候选文章，生成结构化摘要/要点（带证据），渲染 Markdown，写 `reports(report_type=daily)` + `report_citations`，同 run 跑 Reviewer |
| `weekly_report` | 在日报基础上追加趋势信号与知识沉淀章节（`[article_id]` 改写为报告引用号 `[n]`） |
| `interpret_article` | 单条资讯解读（`report.interpret.v1`，强模型），写 `reports(report_type=custom, title="单篇解读｜…")` + 引用；复用未发布解读；失败两次或模型不可用降级模板 |
| `qa` | 带引用问答（见 [search-qa.md](search-qa.md)） |

## 2. 引用与证据约束

- 正文所有结论带 `[n]` 编号引用；`report_citations(report_id, ref_no, article_id, ...)` 与编号一一对应。
- 要点与解读要点要求原文可定位（`services/interpretation.py` 做证据子串校验并丢弃不匹配项）。
- 解读结构：发生了什么 / 为什么值得关注 / 解读要点（附原文证据）/ 谁应该关注 / 可靠性提示 / 引用列表。
- **待证实规则**：T3/T4 或 `unverified` 文章不得出现「重点关注」；推荐级别由 `recommendations.py` 计算（重点推荐 / 值得关注 / 一般关注），默认 `final_score ≥ 75` 且最近 7 天。
- 状态：生成后 `reviewing`（Reviewer 运行）→ 人工发布 `published`；`report_auto_publish=false` 默认必须人工审核（Q17）。

## 3. Reviewer（Review Layer）

| 检查 | 类型 | 规则/实现 |
|---|---|---|
| `citation_check` | 规则 | 引用存在、编号连续、正文 `[n]` 可解析、证据片段匹配、知识引用非空 |
| `dedup_check` | 规则 | 重复文章/事件/知识条目检测 |
| `fact_check` | LLM | 对报告抽样句子（上限 `report_fact_check_sentences=6`）逐句核查是否被引用原文支持 |

- 结果写入 `reviews`（`reviewer_type='auto'`，verdict：`pass` / `needs_revision` / `fail`）。
- 人工审核：`GET /api/v1/reviews/pending` 返回待审报告与高分文章抽检（默认每日 10 篇）；`POST /api/v1/reviews` 写 `reviewer_type='human'`、`reviewer_id`，并回写 Langfuse event `human_review.submitted` + score（T-20）。
- 人工结论 `needs_revision`/`fail` 可使 run 进入等待修订/人工处理。

## 4. 测试

- 单元：`test_interpretation.py`（8 例）、`test_report_insights.py`。
- 集成：`test_phase1_db.py`（报告/引用/审核）、`test_phase2_db.py`（周报趋势章节与 fact_check）。
- 真实链路：run 61/81 日报 9 引用 + citation/dedup check pass。
