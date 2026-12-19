# 功能需求：资讯采集（Collector）

## 需求条目

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-COL-01 | 按信源清单定时抓取 RSS、API 与网页，一期接入 15 个信源 | ✅ | `app/collectors/adapters.py`（rss/github_api/html/playwright/signals_only）、`service.py`、`app/agents/collector.py`、`app/workers/tasks/collect.py`（Beat 每 5 分钟 `dispatch_due_sources`） |
| FR-COL-02 | 提取正文、标题、作者、发布时间等元数据 | ✅ | RSS/Atom、GitHub Releases API、HTML + 站点选择器 + trafilatura、Playwright 渲染；`html_extract.py` 编码兜底、OG/JSON-LD、分页 |
| FR-COL-03 | 多级去重：URL 规范化、内容哈希、SimHash 近重复、向量相似度 | ✅ | L1/L2 `pipeline/url.py`；L3 `pipeline/dedup.py`（SimHash 64 位，汉明距离 ≤ 3，7 天窗口）；L4 多 chunk 余弦 ≥ 0.95（`multi_chunk_similarity`） |
| FR-COL-04 | 遵守 robots.txt 与请求频率限制，使用明确 User-Agent | ✅ | `collectors/robots.py`（缓存 24h）、`ratelimit.py`（同域名并发 1、间隔 ≥ 1s）、`USER_AGENT=AIRadarBot/0.1` |
| FR-COL-05 | 记录每次抓取状态与失败原因（`crawl_runs`） | ✅ | `crawl_runs.status ∈ running/success/partial/failed`、`error`、`items_found/items_new` |
| FR-COL-06 | 连续失败的信源自动停用并告警 | ✅ | `sources.consecutive_failures` 达阈值（默认 5）→ `enabled=false` + `services/alerts.py` 告警 |

## 业务规则

1. **待证实来源**：仅有 T3/T4 来源的事件 `verification_status=unverified`；T3 社区源（如 Hacker News）按 `signals_only` 只写外部信号，不产出事实文章。
2. **快照边界**：默认 `store_full_text=false`；正文快照写对象存储（S3/MinIO）内部使用，保留 180 天。
3. **重复记录**：L1~L3 命中的重复文档按 Q14 保留 `raw_documents` 记录用于审计，跳过后续分析且不计入 `items_new`。
4. **站点改版**：`source_healthcheck.py` 输出结构指纹与 `structure_changed` 告警；每个信源在 `backend/tests/fixtures/sources/` 至少有一份验收样本。
5. **Playwright 降级**：缺少浏览器时自动降级 HTTP 抓取并标记，不阻塞采集。

## 当前信源

- 一期 15 个：arXiv cs.AI/cs.CL/cs.LG、Hugging Face Daily Papers、OpenAI、Anthropic、Google DeepMind、Hugging Face Blog、GitHub Releases、GitHub Trending、机器之心、量子位、TechCrunch AI、Hacker News、Simon Willison。
- 三期新增 3 个政策源：欧盟 AI Act、NIST AI、国家网信办。
- 清单与分级见根目录 [sources.md](../../../sources.md)。

## 验收与测试

- 单元：`tests/unit/test_url.py`、`test_collector.py`、`test_robots_rules.py`、`test_github_api_check.py`、`test_source_fixtures.py`、`test_external_signals.py`。
- 集成：`tests/integration/test_collector_db.py`。
- 脚本：`scripts/source_healthcheck.py`、`scripts/seed_sources.py`、`scripts/smoke_analyst.py`。
