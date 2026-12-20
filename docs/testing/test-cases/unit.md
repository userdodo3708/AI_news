# 单元测试用例目录（backend/tests/unit）

> 共 35 个文件；pytest 统计当前 322 个单元用例（含参数化展开）。下表「函数数」为 `test_*` 函数个数，参数化后实际用例更多。

| 文件 | 函数数 | 覆盖主题 |
|---|---|---|
| `test_analyst_utils.py` | 11 | 粗筛、摘要/要点解析、实体规范化、证据校验辅助、类别 |
| `test_auth.py` | 17 | Argon2id、JWT access/refresh、登录/刷新/me、角色依赖、401/403 矩阵、用户 upsert |
| `test_calibration.py` | 2 | L4/事件阈值扫描与样本不足 warning |
| `test_collector.py` | 12 | RSS/Atom/GitHub/HTML 适配器、去重、失败计数、信号源 |
| `test_eval_labels.py` | 5 | 标注工作表导出/导入/`--promote`/统计 |
| `test_evaluation.py` | 17 | 分类/实体/去重/证据可定位指标、阈值扫描、NDCG/Spearman、回归门禁 |
| `test_external_signals.py` | 4 | GitHub/HN/Hugging Face/Reddit URL 解析与信号类型 |
| `test_github_api_check.py` | 6 | GitHub Releases API 健康检查与重试 |
| `test_health_api.py` | 2 | `/healthz`、`/readyz` |
| `test_heat.py` | 6 | `heat_v1` 公式、增长率、边界输入 |
| `test_interpretation.py` | 8 | 单条解读材料、证据校验、待证实规则、模板降级、Markdown 解析 |
| `test_knowledge_utils.py` | 4 | 标题/实体重叠、规范化、冲突判定辅助 |
| `test_l4_dedup.py` | 4 | 多 chunk 相似度（最大/质心）判重 |
| `test_llm_client.py` | 9 | OpenAI 兼容/Anthropic、推理模型空 content 重试、JSON 提取、成本 |
| `test_mcp_server.py` | 1 | MCP 5 个只读工具自检 |
| `test_models_schema.py` | 5 | ORM 表名/字段与 `schema.sql` 一致性、向量类型 |
| `test_observability.py` | 8 | Langfuse trace/span/generation、脱敏、score、T-xx 埋点 |
| `test_orchestrator.py` | 17 | 意图识别、模板 DAG、参数提取、DAG 校验防环、模型回退、定向复核 goal 解析、专题报告 params |
| `test_password_policy.py` | 7 | 密码长度/弱口令/纯数字策略 |
| `test_perf_report.py` | 7 | P50/P95/P99、按日聚合、目标判定 |
| `test_phase1_utils.py` | 9 | 检索停用词/tsquery 构造、RRF、引用解析 |
| `test_pricing.py` | 4 | 单价表 `pricing_v2` 与 `cost_usd` 估算 |
| `test_report_insights.py` | 6 | 周报趋势/知识章节渲染与引用改写；专题报告时间线/对比/编辑摘要渲染 |
| `test_robots_rules.py` | 4 | robots.txt 解析与路径匹配 |
| `test_runtime_loop.py` | 9 | Loop 预算/步数/工具权限/重试/压缩/JSON 纠正/步骤记录 |
| `test_scoring.py` | 6 | 权重、可信度、阈值分流、version |
| `test_snapshot_cleanup.py` | 4 | 快照删除语义（成功/不存在幂等/失败/非法路径）、清理服务 dry-run/审计/失败保留 |
| `test_security_checks.py` | 7 | 生产 JWT/CORS/DB/Webhook/S3/初始密码校验 |
| `test_smoke_llm.py` | 7 | 冒烟脚本参数与离线行为 |
| `test_source_fixtures.py` | 13 | 25 源样本解析（函数内多参数/多断言） |
| `test_subscriptions_utils.py` | 4 | 订阅校验、目标匹配、频率闸门、Webhook 签名 |
| `test_topic_discovery.py` | 7 | TF-IDF/BERTopic 聚类、标签、新兴窗口 |
| `test_trend_utils.py` | 4 | emerging/surging/declining/co_occurrence 判定 |
| `test_url.py` | 6 | URL 规范化 L1、内容哈希 L2、追踪参数清理 |
