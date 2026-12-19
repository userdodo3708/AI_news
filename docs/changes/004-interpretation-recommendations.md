# 004 单条资讯解读与重点推荐（FR-RPT-01）

- 关联：一期/二期追加功能；需求 FR-RPT-01、FR-QA-01/02；ADR-003、ADR-005
- 时间：2026-12-16

## 背景与目标

满足「单条资讯解读与重点推荐」：对单篇文章生成结构化解读，提供可解释的重点推荐列表；杜绝无证据内容与对未证实来源的过度推荐。

## 技术方案

1. **提示词**：`app/prompts/report.py` `report.interpret.v1`，输出 JSON（发生了什么、为什么值得关注、解读要点+证据、谁应该关注、可靠性提示、推荐级别）。
2. **材料构造**：`services/interpretation.py` 汇总文章摘要、要点、证据、来源等级、事件验证状态为 `ArticleMaterial`；构造证据原文语料用于子串校验。
3. **证据校验**：解读要点 `evidence` 必须是原文可定位子串，不匹配丢弃；两次校验失败或模型不可用 → `fallback_interpretation` 模板降级（`generation_method=template`），并注明「本解读由模板基于已入库摘要与要点生成」。
4. **待证实规则**：`is_unverified`（T3/T4 或无一手来源）时强制不得出现「重点关注」，并追加待证实说明。
5. **推荐级别**：`services/recommendations.py` 按综合分输出 重点推荐 / 值得关注 / 一般关注 + 可解释理由；默认 `final_score ≥ 75`、最近 7 天。
6. **落库与审核**：`ReportAgent.interpret_article` 写 `reports(report_type=custom, title="单篇解读｜…")` + `report_citations`，同 run 跑 Reviewer `citation_check`；未发布解读可复用。
7. **API/前端**：`GET /articles/recommended`、`GET/POST /articles/{id}/interpretation|interpret`；资讯流「重点推荐」、文章详情「单条解读」卡片。

## 影响分析

- 表：`reports`（custom）、`report_citations`、`reviews`；不新增表。
- 成本：每次解读一次强模型调用（`LLM_STRONG`）；同步接口，需 editor+ 权限。
- 降级：模板降级不阻断，返回 `generation_method=template`。

## 验证证据

- 单元：`tests/unit/test_interpretation.py`（8 例：材料、证据剔除、待证实规则、模板降级、Markdown 解析）。
- 集成：`test_phase1_db.py` 新增解读用例。
- 全量：197 passed（当时）。

## 遗留

- 专题综述与日报/周报 LLM 编辑视角（TD-04，P2）。
