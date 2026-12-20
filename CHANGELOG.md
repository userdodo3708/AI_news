# Changelog

本项目版本级变更记录。格式参考 Keep a Changelog；日期为 YYYY-MM-DD。细粒度模块改动见 `docs/changes/` 与 `changes/`。

## [Unreleased] — 阶段 4 上线准备（2026-12-20）

### Added
- 第四批 7 个扩展信源（TD-14 余项）：`BATCH2_SOURCES` + `seed_sources.py --include-batch2`、`source_healthcheck.py --include-batch2`、feed 发现后缀补充；健康检查 7/7 ok（`docs/source-health-report-batch2.json`）；7 个 fixtures。
- 外部信号扩展（TD-D22）：Hugging Face 模型 `hf_likes`/`hf_downloads` 与 Reddit 帖子 `reddit_score`/`reddit_comments` 采集，`_discussion` 纳入新信号；迁移 `0004_reddit_comments`。
- 知识冲突向量召回（TD-D23）：同实体/主题 active 条目向量相似召回（≥0.82）+ LLM 矛盾判定，命中双方 `disputed` 并写 `conflict_recall` 审计；不可用时保守跳过。
- 专题报告（TD-04）：`report_type=topic` 时间线/对比表/待证实/引用列表 + 强模型编辑摘要 `report.topic_editor.v1`（校验 `[n]` 引用，失败降级模板）；API/前端入口与 `topic_id`/`focus` 参数。
- 快照保留期清理（TD-D11）：`core/storage.delete_snapshot`、`services/maintenance.cleanup_snapshots`（dry-run、成功后清空 `snapshot_path` + `raw_meta.snapshot_cleanup` 审计、失败保留路径重试）、Celery `maintenance.cleanup_snapshots`（Beat 每日 04:00，Beat 12→13 项）、CLI `scripts/cleanup_snapshots.py`；单元/集成测试。
- 订阅命中触发定向知识复核（TD-D24）：`orchestrator.build_reconcile_goal`/`extract_reconcile_params`、Knowledge Agent `reconcile` 定向模式（目标文档幂等入库、范围内过期检查、实体归一、`reconcile_targets` 审计）、`match_and_notify` 可注入回调（仅新通知触发）、Celery `knowledge.reconcile_targets` 任务并在 Beat 任务/API 注入；单元/集成测试。

### Changed
- 测试基线：350 passed（322 单元 + 28 DB 集成）；ruff、前端 typecheck/build 通过；需求矩阵 v3.11（95 行：✅ 78 / 🟡 16 / ⬜ 1）；FR-RPT-03 ✅；TD-04、TD-D22、TD-D23 关闭；TD-14 余项第四批落地。
- 阶段 4 计划更新：任务 #4、#5（隔离环境生产部署演练通过：生产覆盖 compose + scram-sha-256、security errors=0、迁移 `0004_reddit_comments`、强密码账号/RBAC 401·403、备份恢复 28 表/2 用户）、#7（前端容器镜像构建成功并验证 HTTP 200）、#8、#9、#10 完成；文档同步（需求/backlog/README/测试目录/部署与模块设计）。

## [文档结构规范化] — 2026-12-19

### Changed
- 重新组织文档结构为 `docs/{requirements,architecture,api,database,development,testing,decisions,changes}`、`plans/`、`changes/`；旧文档迁移并在原路径保留跳转说明。
- `README.md` 更新项目目录、文档体系与开发约束导航；`AGENTS.md` 与 `CLAUDE.md` 同步写入开发约束边界；新增本 `CHANGELOG.md`。
- 新增需求版本（v1.0/v2.0/v3.0）与功能拆分、架构与模块设计、API 接口、数据库表字典与迁移规范、测试策略/回归清单/用例、ADR-001~013、模块改动影响分析（docs/changes 001~009）。
- 计划归档：开发计划 v0.5、实施计划 v1.5、进度与完成度报告（2026-12-17）迁入 `plans/archive/`；技术债迁为 `plans/backlog.md`；当前阶段进入阶段 4「上线准备与持续质量」。

## [v3.0 / P1 质量基线] — 2026-12-17

### Added
- 18 个信源最小验收样本与 `test_source_fixtures.py`（28 例）；`html_extract.py` 站点选择器/编码兜底/OG+JSON-LD/分页；`render.py` Playwright 降级；`source_healthcheck.py` 结构指纹与 `structure_changed`。
- `eval_cases.label_source/labeled_by/labeled_at`（Alembic `0003_eval_label_source`）与 `scripts/eval_labels.py` 金标导出/导入/`--promote`/统计；`eval_regression.py --seed-limit` 与 `--label-source auto`。
- L4 多 chunk 判重（`pipeline.dedup.multi_chunk_similarity`）、实体向量+LLM 合并、`services/topic_discovery.py` 候选话题发现（Beat `discover-topics` 02:30）、`scripts/calibrate_thresholds.py`。
- 认证与 RBAC：Argon2id + JWT access/refresh、`/auth/login|refresh`、`/me`、admin/editor/viewer 保护；前端 `/login` 与 token 自动刷新（`tests/unit/test_auth.py` 51 例）。
- 模型单价表 `pricing_v2` 与 `cost_usd` 归集、Langfuse `cost_details`、`/api/v1/meta/pricing`。
- 生产安全：`deploy/docker-compose.prod.yml`（scram-sha-256 + 必填密码）、`.env.production.example`、`app/core/security_checks.py` 启动门、`scripts/security_check.py`；默认账号弱密码治理（`seed_users.py --random`）。
- 评估回归 CI 门禁（`--compare --fail-on-regression --max-regression 0.05`）；GitHub Actions 5 job 实跑通过（run `50058138820`、`50065857290`）。

### Changed
- 测试基线：321 passed（304 单元 + 17 DB 集成）；需求矩阵 v3.9（95 行：✅ 76 / 🟡 18 / ⬜ 1）；启用信源 18 个（15 一期 + 3 政策）。

## [v3.0 / 三期完成] — 2026-12-16

### Added
- 订阅与通知：`services/subscriptions.py`（topic/entity/source/keyword 匹配、`min_score`、realtime/daily/weekly 闸门、去重、站内/邮件/Webhook HMAC + 重试）、Beat `match-subscriptions`(600s)/`deliver-notifications`(120s)、`/subscriptions`、`/notifications` 与前端页面。
- 图谱：`/api/v1/graph`、`/entities/{id}`、`/entities/{id}/relations`；前端 `/graph`、`/entities/[id]`。
- 政策信源：EU AI Act、NIST AI、国家网信办（`--include-policy`，健康检查 3/3 ok）。
- MCP Server：5 个只读工具与 `run_mcp_server.py`（stdio/sse/streamable-http + `--selftest` 5/5）。
- 部署与运维手册（现 `docs/development/deployment.md`）。
- 二期补齐：单条资讯解读与重点推荐（FR-RPT-01）、重点推荐接口与前端卡片、BERTopic/TF-IDF 候选话题发现雏形、评估 `importance_rank`/`--compare`、Embedding 切换本地 ONNX bge-m3 与 `reindex_embeddings.py`。

### Changed
- 周报增加趋势/知识章节；Reviewer 增加 LLM `fact_check`；Embedding 默认 `local_onnx`（1024 维）。

## [v2.0 / 二期完成] — 2026-12-16

### Added
- Knowledge Agent：事件归并（余弦 0.85 + 标题/实体重叠）、T1 优先 canonical、待证实判定、tag→topic、知识四状态与强制引用、实体归一合并。
- Trend Agent：GitHub/HN 外部信号、`heat_v1` 每日指标、emerging/surging/declining/co_occurrence、强模型证据化解读。
- 知识库/实体/主题/图谱/趋势 API 与前端 `/trends`、`/knowledge`。
- 进度与文档拆分：IMPLEMENTATION-PLAN、PROGRESS、TECHNICAL-DEBT（后迁入 plans/）。

## [v1.0 / 一期 MVP] — 2026-12-14 ~ 2026-12-15

### Added
- 阶段 0：27 表 + Alembic 基线、15 信源健康检查与种子、Docker Compose、Next.js 脚手架、LLM/Embedding 冒烟、CI 配置。
- Runtime（Agent Loop/工具白名单/预算步数/上下文压缩/步骤审计）、Orchestrator 模板 DAG、LangGraph 编排与 PostgresSaver、人工审核中断。
- Collector：RSS/HTML/GitHub API/Playwright/signals-only 适配器、robots/限速、L1~L3 去重、快照、失败停用、`crawl_runs`。
- Analyst：粗筛、忠实摘要与逐字证据、实体关系、`scoring_v1`、分块向量化、L4 判重。
- 混合检索与带引用问答、日报/周报基础版、Reviewer 规则校验、业务 API、前端核心页面、评估集 v1。
- 单条解读与重点推荐（见 v3.0 段亦列）。

## [v0.5 / 架构基线] — 2026-12-14 之前

### Added
- 开发计划文档 v0.5：架构、数据层、Agent 设计、评分与热度公式、API 清单、Celery 调度、认证、前端规划、评估与测试策略（归档于 `plans/archive/development-plan-v0.5.md`）。
- 评审决议 Q1~Q20（`docs/decisions/review-decisions.md`）。
