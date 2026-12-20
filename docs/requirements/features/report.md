# 功能需求：报告生成（Report Generation）

## 需求条目

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-RPT-01 | 单条资讯解读与重点推荐 | ✅ | `app/agents/report.py`（`interpret_article`）、`app/services/interpretation.py`、`app/services/recommendations.py`、`app/prompts/report.py`（`report.interpret.v1`） |
| FR-RPT-02 | 每日简报 | ✅ | Beat `daily-brief` 每日 07:30；`reports(report_type=daily)` + `report_citations` |
| FR-RPT-03 | 每周周报、专题综述 | ✅ | 周报周一 07:30 生成，含趋势/知识章节；专题报告（`report_type=topic`，时间线/对比表 + 强模型编辑摘要 `report.topic_editor.v1` + 模板降级，TD-04 关闭 2026-12-20） |
| FR-RPT-04 | 所有报告带编号引用 `[n]`，对外展示附原文链接 | ✅ | `report_citations(ref_no)` 与正文 `[n]` 对应；Reviewer `citation_check`；前端详情展示引用与链接 |

## 报告类型

| 类型 | 触发 | 状态流转 |
|---|---|---|
| `daily` 日报 | Beat 07:30 / `POST /reports` | `reviewing` → `published`（人工发布，`report_auto_publish=false`） |
| `weekly` 周报 | Beat 周一 07:30 / `POST /reports` | 同上 |
| `custom` 单条解读 | `POST /articles/{id}/interpret` | 复用未发布解读，经过 Reviewer `citation_check` |
| `topic` 专题报告 | `POST /reports`（`report_type=topic`、`topic_id`/`focus`） | 同 daily/weekly；正文含编辑摘要/时间线/对比表，需人工发布 |

## 约束与降级

- **证据校验**：要点/解读要点必须是原文可定位子串；两次校验失败或模型不可用时降级模板（`generation_method=template`）。
- **重点推荐分级**：`重点推荐` / `值得关注` / `一般关注`；默认 `final_score ≥ 75` 且最近 7 天。
- **待证实规则**：T3/T4 或 `unverified` 事件文章不得出现「重点关注」，必须注明「待证实」。
- **人工审核**：报告发布前进入 `waiting_review`/`reviewing`，由 editor+ 审核发布；审核结论写 `reviews` 并回写 Langfuse score（T-20）。

## 验收与测试

- 单元：`test_interpretation.py`（8 例）、`test_report_insights.py`。
- 集成：`tests/integration/test_phase1_db.py`、`test_phase2_db.py`、`test_topic_report_db.py`。
- 实测：run 61/81 日报 9 引用 + Reviewer pass；run 60 引用问答。
