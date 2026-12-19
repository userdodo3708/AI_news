# API：资讯与单条解读

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/articles` | 公开读 | 资讯流：分类/关键词/最低分/分页筛选 |
| GET | `/api/v1/articles/recommended` | 公开读 | 重点推荐列表（默认 `final_score ≥ 75`、最近 7 天） |
| GET | `/api/v1/articles/{article_id}` | 公开读 | 文章详情（摘要、要点+证据、实体、事件、引用报告） |
| GET | `/api/v1/articles/{article_id}/interpretation` | 公开读 | 最近一次单条解读（未生成 404） |
| POST | `/api/v1/articles/{article_id}/interpret` | editor+ | 同步生成单条解读并跑 Reviewer 引用校验 |

## GET /api/v1/articles

常用参数：`category`、`source_id`、`q`、`min_score`、`page`、`page_size`。

返回 `{items, total, page, page_size}`。文章字段：`id/title/url/source/author/published_at/summary/summary_zh/key_points[{point,evidence}]/category/tags/importance_score/novelty_score/credibility_score/final_score/status/duplicate_of/event_id/model_version/prompt_version/analyzed_at/created_at`，详情额外带 `entities`、`event`、`reports`、`chunk_count`。

## GET /api/v1/articles/recommended

参数：`limit`、`min_score`、`days`、`category`、`source_id`。每项附可解释理由与推荐级别（重点推荐 / 值得关注 / 一般关注）。

## POST /api/v1/articles/{article_id}/interpret

返回：`report_id/status/interpretation/content_md/citations/generation_method`（`llm` 或 `template`）。解读包含「发生了什么 / 为什么值得关注 / 解读要点（附原文证据）/ 谁应该关注 / 可靠性提示 / 引用列表」。T3/T4 或待证实文章不会出现「重点关注」。

## 字段边界

- `summary` 为忠实摘要，`key_points[].evidence` 为原文证据片段；详情不返回抓取快照全文。
- `status` 取值示例：`analyzed`、`reviewed`、`rejected`、`duplicate` 等。
