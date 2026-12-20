# DB 集成测试用例目录（backend/tests/integration）

> 全部标记 `@pytest.mark.db`，默认跳过；需 `RUN_DB_TESTS=1` 与真实 PostgreSQL（pgvector + pg_trgm）。当前 10 个文件、28 例。CI `backend-db` 用 `pgvector/pgvector:pg16` + `schema.sql` 运行全量 pytest。

| 文件 | 例数 | 覆盖主题 |
|---|---|---|
| `test_collector_db.py` | 5 | 单源抓取落库（`crawl_runs`/`raw_documents`）、L1 URL 去重、L2 内容哈希去重、连续失败停用、快照失败降级 |
| `test_analyst_db.py` | 1 | 分析流水线端到端（fake LLM）：文章/分块/实体/关系落库，L4 相同正文判重且不写 chunks |
| `test_phase1_db.py` | 2 | 混合检索（关键词+向量）、`/articles` 列表/详情、报告生成与引用、待审核队列、单条解读 |
| `test_phase2_db.py` | 4 | 事件归并与 canonical T1 优先、unverified 判定、知识条目+强制引用+四状态、实体合并、每日指标、趋势信号 evidence、周报趋势章节与 fact_check；HF/Reddit 外部信号采集与 24h 去重 |
| `test_phase3_db.py` | 6 | 订阅匹配（topic/entity/source/keyword）、`min_score`、频率闸门、去重、通知投递（站内/Webhook 签名/失败重试计数）；订阅命中触发定向复核回调（新通知触发一次/重复不触发/异常隔离/未注入兼容） |
| `test_maintenance_db.py` | 2 | 快照保留期清理（保留期过滤、dry-run、成功后清空路径与 raw_meta 审计、失败保留重试、幂等） |
| `test_reconcile_targets_db.py` | 1 | 定向知识复核（目标文档入库/事件/知识+citation、范围内过期、范围外不变、审计步骤、重跑幂等） |
| `test_knowledge_conflict_db.py` | 2 | 知识冲突向量召回 + LLM 判定（disputed/审计/LLM 不可用保守策略） |
| `test_topic_report_db.py` | 2 | 专题报告（LLM 编辑摘要与引用校验/时间线/对比；LLM 不可用模板降级） |
| `test_quality_baseline_db.py` | 3 | 多 chunk 判重（首 chunk 不同第二 chunk 相同仍判重）、实体向量+LLM 合并审计、候选话题聚类写入 |

## 测试环境

- 数据库：`postgresql+psycopg://airadar@localhost:5432/airadar`（本地 compose）或 CI service。
- 初始化：本地 `scripts/init_db.py` 或 `alembic upgrade head`；CI 直接执行 `schema.sql`。
- 外部依赖：LLM/Embedding 使用 `tests/fakes.py` 与本地确定性向量；不访问网络。
- 数据隔离：用例使用独立前缀/事务/清理，避免污染开发库数据。

## 新增集成测试约定

1. 文件名 `test_<phase或领域>_db.py`，模块顶部 `pytestmark = pytest.mark.db`。
2. 覆盖真实约束（唯一键、CHECK、外键、upsert、事务回滚）。
3. 涉及迁移时额外验证新 revision 的 upgrade/downgrade（或在 `test_models_schema.py` 中校验）。
