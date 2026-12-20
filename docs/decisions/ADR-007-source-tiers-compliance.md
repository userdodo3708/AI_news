# ADR-007：信源四级分层与抓取合规硬约束

- 状态：Accepted
- 日期：2026-12-14
- 关联：NFR-COMP-01、NFR-COMP-02、NFR-REL-01、FR-COL-04~06、`sources.md`、Q10/Q14/Q16/Q20

## 背景

信源可信度与抓取行为直接决定系统输出的事实性与合规风险。需要明确的来源权重、待证实规则、robots/限速/UA、失败停用和全文存储边界。

## 决策

1. **四级权重**：T1 一手 1.0、T2 权威媒体 0.7、T3 社区 0.5、T4 个人博客 0.4；`sources.credibility_tier`、`source_weight`。
2. **事件主文章**：同事件优先 T1 为 canonical；仅 T3/T4 事件 `unverified`；T3 社区源只作热度信号（`external_signals`），不单独作为事实来源。
3. **抓取硬约束**：
   - 抓取前检查 robots.txt，按域名缓存 24h；禁止路径置 `robots_allowed=false` 并停用；
   - 域名限速（默认并发 1、间隔 ≥ 1s），明确 `USER_AGENT=AIRadarBot/0.1`；
   - 连续失败达 `SOURCE_MAX_CONSECUTIVE_FAILURES=5` 自动停用并告警（`ALERT_WEBHOOK_URL`）；
   - GitHub Releases 因 `robots.txt` 的 `Disallow: /*.atom$` 改用 GitHub REST API（Q20，`GITHUB_TOKEN`）。
4. **内容边界**：默认 `sources.store_full_text=false`，只存摘要与元数据；正文快照存内部对象存储（MinIO/S3），保留 180 天（Q16）；对外展示附原文链接；付费墙只存元数据；不接入 X、微信公众号。
5. **上线前验证**：每个信源先跑 `scripts/source_healthcheck.py`，按报告启用；持续结构指纹变化告警；每源保留解析样本。

## 影响

- 一期 15 源 + 三期 3 政策源 + 第四批扩展 7 源（2026-12-20，健康 7/7 ok）= 25 源配置；后续扩源按同一健康检查流程。
- 快照清理任务（TD-D11）已于 2026-12-20 落地（维护任务每日 04:00，见 [docs/changes/010-snapshot-retention-cleanup.md](../changes/010-snapshot-retention-cleanup.md)）。

## 验证

`tests/unit/test_robots_rules.py`、`test_github_api_check.py`、`test_source_fixtures.py`、`test_collector.py`、`tests/integration/test_collector_db.py`；健康报告 `docs/source-health-report*.json`。
