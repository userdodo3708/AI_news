# 模块设计：Collector（采集）

> 代码：`backend/app/collectors/`、`backend/app/agents/collector.py`、`backend/app/workers/tasks/collect.py`、`backend/scripts/source_healthcheck.py`、`seed_sources.py`。

## 1. 组件

| 文件 | 职责 |
|---|---|
| `adapters.py` | 适配器：`rss`（feedparser）、`html`（trafilatura + 站点选择器）、`github_api`（GitHub REST Releases）、`api`；返回 `RawItem`，失败抛 `AdapterError`；`SignalsOnlySource` 表示只产信号不产文章（Hacker News） |
| `html_extract.py` | 站点选择器（CSS → XPath）、编码兜底（含 GBK）、OG/JSON-LD 元数据、query/path 分页、可见文本长度 |
| `render.py` | Playwright 渲染；`RenderUnavailable` 时降级 HTTP 抓取并标记 |
| `robots.py` | robots.txt 获取、解析、缓存（`robots_cache_hours=24`） |
| `ratelimit.py` | 域名级限速（默认并发 1、请求间隔 ≥ 1s） |
| `service.py` | 单源抓取流程：robots → 拉取 → 解析 → L1~L3 去重 → 快照 → 写 `raw_documents`/`crawl_runs`/`sources` 状态 → 失败计数/停用/告警 |
| `external.py` | 从已分析文章 URL 识别 GitHub 仓库/HN item，采 stars/forks、points/comments 写 `external_signals` |
| `agents/collector.py` | 任务入口：按参数选择信源、逐源调用 service、汇总 `crawl_run_ids/new_document_ids/duplicates_skipped/failures` |

## 2. 去重分级

| 级别 | 位置 | 规则 |
|---|---|---|
| L1 URL 规范化 | `pipeline/url.py` | 去 `utm_*` 等追踪参数、统一 https、去尾斜杠、小写 host → `sha256` 写 `url_hash`，冲突跳过 |
| L2 内容哈希 | `pipeline/url.py` / service | 正文规范化后 `sha256` → `content_hash`；命中保留 raw_document 记录并标 `raw_meta.dedup`，跳过分析，不计入 `items_new`（Q14） |
| L3 SimHash | `pipeline/dedup.py` | 64 位，汉明距离 ≤ 3（`simhash_max_distance`），仅与 7 天内文档比较 |
| L4 向量相似度 | Analyst | 多 chunk 最大相似度/质心，余弦 ≥ 0.95 → `articles.duplicate_of` |

## 3. 抓取合规（硬约束）

- 请求前检查 robots.txt；被禁止路径记 `sources.robots_allowed=false` 并停用。
- 按域名限速；User-Agent 默认 `AIRadarBot/0.1 (+contact-pending)`，上线前替换真实联系方式。
- 连续失败达到 `source_max_consecutive_failures=5` → 自动 `enabled=false` 并调用 `services/alerts.py` 告警。
- 默认 `sources.store_full_text=false`；正文快照仅内部对象存储，保留 180 天；超期快照由维护任务 `cleanup_snapshots`（Beat 每日 04:00，TD-D11）按 `S3_SNAPSHOT_RETENTION_DAYS` 清理，删除成功后清空 `raw_documents.snapshot_path` 并写 `raw_meta.snapshot_cleanup` 审计，失败保留路径重试。

## 4. 健康检查

`scripts/source_healthcheck.py`：robots、RSS/HTML/API 探测、元数据覆盖率、结构指纹（`structure` / `structure_changed`）、Playwright 分支；输出 JSON（`docs/source-health-report.json`、`docs/source-health-report-policy.json`）。`seed_sources.py` 支持 `--dry-run`、`--update-existing`、`--enable-from-report`、`--include-policy`。

## 5. 测试与样本

- `tests/unit/test_collector.py`、`test_url.py`、`test_robots_rules.py`、`test_github_api_check.py`、`test_external_signals.py`、`test_source_fixtures.py`（25 源 fixtures）。
- `tests/integration/test_collector_db.py`（L1/L2 落库、失败停用）。
