# API：知识库、实体、主题与图谱

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/knowledge` | 公开读 | 知识条目列表（kind/status/entity_id/topic_id/q、limit/offset） |
| GET | `/api/v1/knowledge/{item_id}` | 公开读 | 条目详情 + 引用（含原文链接） |
| GET | `/api/v1/entities` | 公开读 | 实体列表（`q`、`entity_type`、limit/offset），按提及数排序，已合并实体不返回 |
| GET | `/api/v1/entities/{entity_id}` | 公开读 | 实体详情（别名、描述、提及数、关系、相关文章） |
| GET | `/api/v1/entities/{entity_id}/relations` | 公开读 | 关系列表（`direction=in|out|both`、`predicate`） |
| GET | `/api/v1/topics` | 公开读 | 主题列表 |
| GET | `/api/v1/topics/{topic_id}` | 公开读 | 主题详情（关联文章、指标等） |
| GET | `/api/v1/graph` | 公开读 | 图谱子图：`entity_id` 或 `topic_id`、`depth`(1~2)、`limit` |

## 知识条目字段

`id/kind/title/content/status/entity_id/entity_name/topic_id/topic_name/confidence/supersedes_id/valid_from/valid_to/updated_at`。列表附 `citation_count`；详情返回 `citations`（`article_id`、`chunk_id`、`quote`、文章标题与链接）。

状态：`active` / `outdated` / `superseded` / `disputed`。kind 示例：`fact` / `definition` / `timeline`。

## 图谱

- `GET /api/v1/graph?entity_id=5&depth=1&limit=30`：以实体为中心返回节点（实体/主题/文章关系）与边（`predicate`、`confidence`、来源文章）。
- `GET /api/v1/graph?topic_id=5&depth=2&limit=30`：主题子图。
- 前端 `/graph` 使用 ECharts force 展示，`/entities/[id]` 展示关系与文章。

## 约束

- 图谱/知识/实体均为只读接口；写入由 Agent 流水线（Knowledge/Analyst）与脚本完成。
- 对外展示只含摘要/要点/引用链接，不含快照全文。
