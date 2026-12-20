# API：报告与人工审核

## 报告

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/reports` | 公开读 | 报告列表（`report_type`、`status`、limit/offset），含 `citation_count` |
| GET | `/api/v1/reports/{report_id}` | 公开读 | 报告详情（`content_md` + `citations`） |
| POST | `/api/v1/reports` | editor+ | 触发报告生成任务（202；支持 `daily`/`weekly`/`topic`） |
| POST | `/api/v1/reports/{report_id}/publish` | editor+ | 审核通过并发布（`reviewing → published`） |

`POST /api/v1/reports` 请求：

```json
{"report_type": "topic", "period_start": null, "period_end": null, "topic_id": 5, "focus": "Agent 记忆"}
```

`report_type ∈ daily|weekly|topic`；`topic_id` 可选（专题报告按主题筛选）；`focus` ≤ 500 字符（专题报告标题标签；无 `topic_id` 时作为关键词过滤标题/摘要；有 `topic_id` 时仅作标题标签）；`period_start/period_end` 默认：daily 当天、weekly 近 7 天、topic 近 14 天。

专题报告正文包含「编辑摘要 / 时间线 / 对比与观察 / 待证实 / 引用列表」；编辑摘要由强模型（`report.topic_editor.v1`）只依据编号材料生成并校验 `[n]` 引用，失败/不可用时降级模板，`[n]` 与 `report_citations` 一一对应。

报告详情字段：`id/report_type/title/period_start/period_end/topic_id/status/agent_run_id/published_at/created_at/content_md/citations[]`。

引用项：`ref_no/article_id/title/url` 等；正文 `[n]` 与 `ref_no` 对应。

## 人工审核

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/reviews` | editor+ | 审核记录列表（可按 target 过滤） |
| GET | `/api/v1/reviews/pending` | editor+ | 待审队列：待审核报告 + 高分文章抽检 |
| POST | `/api/v1/reviews` | editor+ | 提交人工审核结论（201） |

`POST /api/v1/reviews` 请求：

```json
{
  "target_type": "report",
  "target_id": 8,
  "verdict": "pass",
  "check_type": "human_review",
  "details": {}
}
```

- `target_type ∈ article|report|knowledge_item|trend_signal`
- `verdict ∈ pass|fail|needs_revision`
- `check_type ∈ fact_check|citation_check|dedup_check|human_review`
- 记录 `reviewer_type='human'`、`reviewer_id=当前用户`，并回写 Langfuse event `human_review.submitted` 与 score（report → `human_citation_accuracy`，article → `human_faithfulness`）。

状态流转：报告生成后 `reviewing`，Reviewer 记录 `citation_check` / `dedup_check` / `fact_check`；人工 `publish` 后 `published`。`report_auto_publish=false` 默认必须人工发布。
