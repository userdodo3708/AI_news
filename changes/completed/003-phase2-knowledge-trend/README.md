# 003 二期：知识与趋势（phase2-knowledge-trend）

- 状态：✅ 已完成（核心范围）
- 日期：2026-12-16
- 关联：`plans/archive/phase-02-knowledge-trend.md`、`docs/requirements/v2.0.md`、`docs/changes/002-knowledge-event-graph.md`、`003-trend-heat-signals.md`、`004-interpretation-recommendations.md`

## Proposal

二期目标：事件聚类、知识沉淀、趋势看板、周报自动生成、评估集与回归扩展；追加单条资讯解读与重点推荐。

## Design

- Knowledge Agent：事件归并（余弦 0.85 + 标题/实体重叠）、canonical T1 优先、待证实判定、tag→topic、知识四状态 + 强制 citation、实体归一合并。
- Trend Agent：外部信号 GitHub/HN、`heat_v1` 每日指标 upsert、四类信号、强模型证据化解读、周趋势。
- Report/Reviewer：周报趋势/知识章节（引用编号改写）、LLM `fact_check`、单条解读（证据校验 + 模板降级）+ 重点推荐。
- API/前端：`/knowledge`、`/entities`、`/topics`、`/graph`、`/trends/*`；`/trends`、`/knowledge` 页面。
- 评估：`importance_rank`、`--compare` 批次对比。

## Tasks

| 任务 | 状态 |
|---|---|
| Knowledge Agent 与知识表写入 | ✅ |
| Trend Agent、外部信号、Beat 调度 | ✅ |
| 周报深化与 Reviewer fact_check | ✅ |
| 单条解读与重点推荐（FR-RPT-01） | ✅ |
| 知识库/趋势 API 与页面 | ✅ |
| 评估扩展 | ✅ |

## Test Plan / 结果

- 158 单元 + 10 DB 集成（当时）；ruff、前端 14 路由构建通过。
- 实库：9 事件（7 corroborated / 2 unverified）、42 主题、1 fact 知识条目+1 引用、43/47 指标行、信号 0（数据未达阈值，符合预期）。
- 强势解读真实强模型输出带 `[article_id]` 并会给出「证据不足，不作判断」。
- 单条解读新增 8 例单元 + 1 集成，全量 197 passed（当时）。

## 遗留

- BERTopic 候选话题、实体向量合并、L4 多 chunk 判重在 007 补齐。
- 人工金标（TD-10）、外部信号扩展（TD-D22）、冲突召回（TD-D23）、专题报告（TD-04）。
