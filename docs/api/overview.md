# API 文档总览

## 1. 基本约定

- 基础前缀：`/api/v1`（健康检查 `/healthz`、`/readyz` 在根路径）。
- 格式：JSON；时间 ISO 8601（timestamptz 带时区）；ID 为整数。
- 在线文档：`http://localhost:8000/docs`（OpenAPI）。
- 列表：`limit` / `offset`（部分为 `page` / `page_size`），上限一般 100；返回 `items` 与总数/分页信息。
- 错误：FastAPI 默认 `{"detail": ...}`；401 未认证（`WWW-Authenticate: Bearer`）、403 角色不足、404 不存在、422 参数校验失败。
- 流式：`/api/v1/runs/{id}/stream` 与 `/api/v1/qa`（`stream=true`）使用 SSE（`text/event-stream`）。

## 2. 认证与权限

- `Authorization: Bearer <access_token>`；refresh token 通过 `POST /api/v1/auth/refresh` 轮换。
- 角色：`admin` > `editor` > `viewer`。
- 公开接口：`/healthz`、`/readyz`、`/auth/login`、`/auth/refresh`、只读查询接口（articles/sources/reports/knowledge/entities/topics/graph/trends/search/runs 查询/meta）。
- 受保护接口：
  - `viewer+`：`/me`、`POST /qa`、订阅 CRUD 与 `/notifications*`（本人数据）；
  - `editor+`：`POST /runs`、`POST /runs/{id}/cancel|resume`、`POST /reports`、`POST /reports/{id}/publish`、`POST /articles/{id}/interpret`、`POST /sources/{id}/crawl`、`/reviews*`（列表、待审、提交）、`POST /subscriptions/run`；
  - `admin`：`PATCH /sources/{id}`。

## 3. 接口分组

| 分组 | 文档 | 路径 |
|---|---|---|
| 认证与当前用户 | [interfaces/auth.md](interfaces/auth.md) | `/auth/*`、`/me` |
| 任务与运行追踪 | [interfaces/runs.md](interfaces/runs.md) | `/runs*` |
| 资讯与单条解读 | [interfaces/articles.md](interfaces/articles.md) | `/articles*` |
| 检索与问答 | [interfaces/search-qa.md](interfaces/search-qa.md) | `/search`、`/qa` |
| 知识库、实体、主题、图谱 | [interfaces/knowledge-graph.md](interfaces/knowledge-graph.md) | `/knowledge*`、`/entities*`、`/topics*`、`/graph` |
| 趋势 | [interfaces/trends.md](interfaces/trends.md) | `/trends/*` |
| 报告与审核 | [interfaces/reports-reviews.md](interfaces/reports-reviews.md) | `/reports*`、`/reviews*` |
| 信源与采集 | [interfaces/sources.md](interfaces/sources.md) | `/sources*` |
| 订阅与通知 | [interfaces/subscriptions.md](interfaces/subscriptions.md) | `/subscriptions*`、`/notifications*` |
| 元信息与系统 | [interfaces/meta-system.md](interfaces/meta-system.md) | `/meta/*`、`/healthz`、`/readyz` |

## 4. 未实现 / 与开发计划差异

开发计划 §7 中的以下接口尚未实现，当前通过脚本完成：

- `/crawl-runs` 全局列表（单源列表已有 `GET /sources/{id}/crawl-runs`）；
- `/sources/{id}/test` 健康检查接口（使用 `scripts/source_healthcheck.py`）；
- `/webhooks/test`（投递测试走 `POST /subscriptions/run`）；
- `/evals/*` 评估用例与结果管理（使用 `scripts/eval_regression.py`、`eval_labels.py` 直接读写表）；
- 用户管理 API（使用 `scripts/create_user.py`、`seed_users.py`）；
- `/topics` 的写入/管理接口（当前只读）。

API 变更必须同步本目录对应文件，并在 `/changes` 记录变更。
