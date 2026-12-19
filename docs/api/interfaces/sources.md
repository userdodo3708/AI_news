# API：信源与采集

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/sources` | 公开读 | 信源列表（`enabled` 过滤） |
| PATCH | `/api/v1/sources/{source_id}` | admin | 更新 `enabled`、`fetch_interval_minutes`（5~1440） |
| GET | `/api/v1/sources/{source_id}/crawl-runs` | 公开读 | 单源采集记录（`limit`） |
| POST | `/api/v1/sources/{source_id}/crawl` | editor+ | 手动触发单源采集（202） |

## 信源字段

`id/name/source_type/homepage_url/feed_url/fetch_method/language/credibility_tier/source_weight/fetch_interval_minutes/store_full_text/enabled/robots_allowed/last_status/last_fetched_at/consecutive_failures`

`fetch_method ∈ rss|api|html|playwright|github_api`；`credibility_tier ∈ 1..4`；`source_weight`：T1 1.0 / T2 0.7 / T3 0.5 / T4 0.4。

## 采集记录（crawl_runs）

`id/source_id/started_at/finished_at/status/items_found/items_new/error`；`status ∈ running|success|partial|failed`。

## 管理脚本

- `scripts/seed_sources.py`：写入一期 15 源 / `--include-policy` 追加政策源，支持 `--dry-run`、`--update-existing`、`--enable-from-report`。
- `scripts/source_healthcheck.py`：robots/解析/元数据覆盖率/结构指纹检查，输出 JSON 报告至 `docs/source-health-report*.json`。

## 未实现接口

- 全局 `/crawl-runs`、`/sources/{id}/test` 未提供 HTTP 入口，使用脚本或单源 crawl-runs。
