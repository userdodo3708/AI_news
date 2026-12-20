# 012 第四批扩展信源接入（TD-14 余项）

- 关联：`/changes/completed/011-more-sources-batch2/`；阶段 4 任务 #9（P2）；FR-COL-01、NFR-REL-01
- 时间：2026-12-20

## 背景与目标

按 `sources.md` 非 MVP 清单分批接入新信源：每批先健康检查、保留解析样本，再按报告启用。本批选择 7 个 RSS 来源覆盖 T1 官方博客/研究博客、T2 权威媒体与 T4 个人博客/通讯。

## 技术方案

1. `backend/scripts/seed_sources.py` 新增 `BATCH2_SOURCES` 与 `--include-batch2`，入口均取自 `sources.md`，`feed_url=None` 由自动发现。
2. `backend/scripts/source_healthcheck.py` 新增 `--include-batch2`；`_discover_feed` 与 `app/collectors/adapters.FEED_SUFFIXES` 同步补充 `rss/`、`feed/`、`index.xml`、`atom.xml` 候选后缀（解决 Google Research Blog 首页未声明 alternate 的误判）。
3. 新增 7 个 fixtures 与 `test_source_fixtures.py` RSS 参数化用例。
4. 健康报告：`docs/source-health-report-batch2.json`（7/7 ok）；本地库按报告启用 7 个信源。

## 本批信源

| seed_key | 名称 | 等级 | 频率 | 发现 feed |
|---|---|---|---|---|
| `google_research_blog` | Google Research Blog | T1 | 60m | https://research.google/blog/rss/ |
| `microsoft_research_blog` | Microsoft Research Blog | T1 | 120m | https://www.microsoft.com/en-us/research/feed/ |
| `qwen_blog` | Qwen Blog | T1 | 120m | https://qwenlm.github.io/blog/index.xml |
| `the_verge_ai` | The Verge AI | T2 | 60m | https://www.theverge.com/rss/index.xml |
| `mit_tech_review_ai` | MIT Technology Review AI | T2 | 120m | https://www.technologyreview.com/topic/artificial-intelligence/feed |
| `latent_space` | Latent Space | T4 | 1440m | https://latent.space/feeds/all.xml |
| `lilianweng_blog` | Lil'Log | T4 | 10080m | https://lilianweng.github.io/index.xml |

暂缓：VentureBeat AI 本轮健康检查返回 HTTP 429（限流/反爬），不纳入本批，后续重试评估。

## 影响分析

- 数据库：无 schema 变更；新增 7 条 `sources`（启用）。
- 采集：7 个新域名的抓取受既有 robots/域名限速/连续失败停用约束；每源有 fixtures 回归。
- 成本：T1/T2 高频采集会增加抓取与分析量，沿用粗筛与 token 预算控制。

## 验证证据

- 健康检查（实际网络）：7 ok / 0 degraded / 0 blocked / 0 broken。
- `test_source_fixtures.py`：新增 7 个 RSS 参数化用例通过。
- `seed_sources.py --include-batch2 --dry-run` 共 22 个信源；实库执行 `--include-batch2 --update-existing --enable-from-report ../docs/source-health-report-batch2.json` 新增 7 条、全部 `enabled=true`。
- 全量：ruff 通过，`pytest` **350 passed**（322 单元 + 28 DB 集成）。

## 遗留

- TD-14 余项（更多信源分批接入，含 VentureBeat AI 重试）。
