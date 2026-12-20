# 回归测试清单（Regression Checklist）

> 每次改造按「改动面」勾选执行，并将命令与结果写入对应 `/changes/<NNN>/test-plan.md` 与 `docs/changes/`。未勾选的项需写明原因。

## 0. 通用基线（任何代码改动）

- [ ] `cd backend && .venv/Scripts/python.exe -m ruff check app scripts tests`
- [ ] `cd backend && .venv/Scripts/python.exe -m pytest -q -m "not db"`
- [ ] `cd backend && RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" .venv/Scripts/python.exe -m pytest -q`（涉及 DB/迁移/流水线时必跑）
- [ ] `cd frontend && npm run typecheck && npm run build`（涉及前端或 API 类型时）
- [ ] 更新 `/changes/<NNN>/`、`docs/changes/`、`docs/requirements/traceability-matrix.md` 状态、`plans/current-phase.md`
- [ ] 不提交 `.env`、密钥、快照数据

## 1. 按改动类型

### 1.1 采集 / 信源 / 解析
- [ ] `pytest tests/unit/test_collector.py tests/unit/test_source_fixtures.py tests/unit/test_url.py tests/unit/test_robots_rules.py tests/unit/test_github_api_check.py`
- [ ] `pytest tests/integration/test_collector_db.py`（DB，L1/L2 去重、失败停用）
- [ ] 新信源/选择器变更：`scripts/source_healthcheck.py`（含 `structure_changed`）并更新 `docs/source-health-report*.json`
- [ ] 新信源 fixtures 同步（`backend/tests/fixtures/sources/`）；批量接入检查 `--include-batch2` 与健康报告
- [ ] 不降低 robots/限速/UA/停用阈值等合规配置

### 1.2 分析与评分（Analyst / 评分 / 证据）
- [ ] `pytest tests/unit/test_analyst_utils.py tests/unit/test_scoring.py tests/unit/test_l4_dedup.py`
- [ ] `pytest tests/integration/test_analyst_db.py tests/integration/test_quality_baseline_db.py`
- [ ] 更换模型/提示词：`scripts/eval_regression.py --compare`（含 `summary`、`classification`、`entity_extraction`、`importance_rank`）
- [ ] 证据校验仍会丢弃不匹配证据；L4 多 chunk 判重仍生效

### 1.3 知识 / 事件 / 主题 / 检索问答
- [ ] `pytest tests/unit/test_knowledge_utils.py tests/unit/test_phase1_utils.py tests/unit/test_topic_discovery.py`
- [ ] `pytest tests/integration/test_phase1_db.py tests/integration/test_phase2_db.py tests/integration/test_quality_baseline_db.py tests/integration/test_knowledge_conflict_db.py`
- [ ] 评估：`eval_regression.py --task qa`、`--task dedup`、`--task entity_extraction`
- [ ] 手工/集成确认：无引用的知识条目不会入库；T3/T4 事件不写事实类知识；向量不可用时检索降级 `vector_ok=false`

### 1.4 趋势与报告 / 审核
- [ ] `pytest tests/unit/test_heat.py tests/unit/test_trend_utils.py tests/unit/test_interpretation.py tests/unit/test_report_insights.py tests/unit/test_external_signals.py`
- [ ] `pytest tests/integration/test_phase2_db.py tests/integration/test_topic_report_db.py`
- [ ] 外部信号（GitHub/HN/HF/Reddit）URL 解析见 `tests/unit/test_external_signals.py`；采集集成测试见 `test_phase2_db.py`
- [ ] 专题报告：确认编辑摘要 `[n]` 有效/降级模板、时间线与对比表、`report_citations` 对应
- [ ] 热度公式/信号参数变更：递增 `HEAT_FORMULA_VERSION` / `DETECTOR_VERSION`，更新 `docs/decisions/` 或变更文档
- [ ] 解读/报告变更：确认 `[n]` 引用与 `report_citations` 一致、证据校验、待证实规则、模板降级路径
- [ ] 报告发布仍需人工审核（`report_auto_publish=false`）

### 1.5 订阅与通知
- [ ] `pytest tests/unit/test_subscriptions_utils.py tests/unit/test_auth.py tests/unit/test_orchestrator.py`
- [ ] `pytest tests/integration/test_phase3_db.py tests/integration/test_reconcile_targets_db.py`
- [ ] 确认 `(subscription_id, article_id)` 去重、频率闸门、`min_score=0`、用户隔离、Webhook 签名与重试上限
- [ ] 确认订阅新通知触发定向复核回调（重复轮次不触发、回调异常不影响匹配）与定向 reconcile 幂等/范围内过期

### 1.6 运行时 / 编排 / Celery
- [ ] `pytest tests/unit/test_runtime_loop.py tests/unit/test_orchestrator.py tests/unit/test_observability.py tests/unit/test_llm_client.py`
- [ ] 确认预算/步数硬限制、工具权限白名单、只读重试/写不重试、上下文压缩、JSON 纠正一次
- [ ] 新任务检查幂等键与 Beat 调度表（`app/workers/celery_app.py`）

### 1.7 认证 / 权限 / 安全
- [ ] `pytest tests/unit/test_auth.py tests/unit/test_password_policy.py tests/unit/test_security_checks.py tests/unit/test_health_api.py`
- [ ] 验证 401/403 矩阵与订阅归属；`APP_ENV=production` 安全校验行为
- [ ] `scripts/security_check.py`（可连库检查默认弱密码）

### 1.8 数据库 / 迁移
- [ ] 新库 `alembic upgrade head` 与 `schema.sql` 结构一致；`pytest tests/unit/test_models_schema.py`
- [ ] 全量 DB 集成测试
- [ ] 向量字段/维度变更：`scripts/reindex_embeddings.py --all` + 检索/评估回归
- [ ] 备份与回滚方案写入变更记录

### 1.9 成本 / 定价 / 评估
- [ ] `pytest tests/unit/test_pricing.py tests/unit/test_evaluation.py tests/unit/test_calibration.py tests/unit/test_eval_labels.py tests/unit/test_perf_report.py`
- [ ] 单价/版本变更：`/api/v1/meta/pricing` 核对、`PRICING_VERSION` 递增
- [ ] `scripts/eval_regression.py --compare --fail-on-regression --max-regression 0.05`

### 1.10 前端
- [ ] `npm run typecheck && npm run build`
- [ ] 登录/刷新、资讯流/详情、问答、报告发布、审核台、趋势、知识库、图谱、订阅/通知关键页面手测或浏览器验证
- [ ] 新页面在 `lib/nav.ts` 注册且鉴权符合角色

### 1.11 部署 / CI
- [ ] `docker compose --env-file .env.example -f deploy/docker-compose.yml config --quiet`（及 `--profile frontend`）
- [ ] 生产覆盖：`docker compose --env-file .env.production.example -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml config --quiet`
- [ ] `.github/workflows/ci.yml` 5 job 行为未被破坏

### 1.12 文档 / 结构治理
- [ ] 新文档落在 `docs/` 对应目录；目录变化同步 `docs/architecture/project-structure.md` 与 README
- [ ] 根目录 `AGENTS.md` 与 `CLAUDE.md` 保持同步
- [ ] 旧路径迁移保留跳转说明（如适用）
- [ ] 链接检查无失效（相对路径拼写）

### 1.13 维护任务（快照清理 / TD-D11）
- [ ] `pytest tests/unit/test_snapshot_cleanup.py`
- [ ] `pytest tests/integration/test_maintenance_db.py`（DB）
- [ ] 手工/演练：`scripts/cleanup_snapshots.py --dry-run --database-url ...` 仅列候选；确认失败保留 `snapshot_path`、成功写入 `raw_meta.snapshot_cleanup`
- [ ] Beat `cleanup-snapshots` 每日 04:00 已注册（`celery_app.conf.beat_schedule`）
