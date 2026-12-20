# 011 Design

- 信源定义全部取自 `sources.md`（homepage_url、fetch_method、语言、频率、分级权重），不额外编造入口；`feed_url=None` 由健康检查/采集器自动发现。
- 健康检查：`source_healthcheck.py --include-batch2 --only ...` 输出报告；`--enable-from-report` 仅启用报告中 ok/degraded 的信源。
- 采集：`adapters._discover_feed` 与健康检查使用同一组候选后缀（`feed/feed.xml/rss/rss.xml/rss//feed//index.xml/atom.xml`），避免首页未声明 alternate 时误判。
- 测试：`backend/tests/fixtures/sources/` 新增 7 个最小样本，`test_source_fixtures.py` 参数化解析断言。
- 影响：无 schema 变更；DB 新增 7 个 sources 记录；采集频率按 sources.md（T1 60-120 分钟、T2 60-120 分钟、T4 1440-10080 分钟）。
