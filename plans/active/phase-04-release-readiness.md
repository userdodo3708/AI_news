# 阶段 4：上线准备与持续质量（Active）

- 状态：进行中
- 开始：2026-12-17（P1 上线前收口与质量基线完成后）
- 关联变更：`changes/completed/006-cost-pricing-and-release-hardening/`、`changes/completed/007-p1-quality-baseline/`、`changes/completed/008-docs-structure-normalization/`（文档治理）、`changes/completed/009-snapshot-retention-cleanup/`、`changes/completed/010-subscription-targeted-reconcile/`、`changes/completed/011-more-sources-batch2/`、`changes/completed/012-external-signals-expansion/`、`changes/completed/013-knowledge-conflict-recall/`、`changes/completed/014-topic-report/`
- 需求：NFR-QUAL-03、NFR-PERF-01、NFR-DEP-01、NFR-REL-01、FR-ANA-05、FR-SUB-03、FR-API-07

## 目标

在功能范围完成后，补齐上线所需的可证明质量与运维闭环：人工金标、生产部署演练、性能样本、信源持续告警、数据保留清理，以及 P2 增强项。

## 任务清单

| # | 任务 | 优先级 | 验收 | 状态 |
|---|---|---|---|---|
| 1 | 人工金标复核与扩量（TD-10 余项） | P1 | `eval_labels.py --summary` 显示 human 金标达到规模；`eval_regression --label-source human` 出报告；更新指标结论 | 🟡 进行中：2026-12-22 首批 64 条 human 金标入库（标注人 userdodo3708，AI 辅助逐条原文核对：dedup 30 / qa 9 / summary 9 / classification 9 / entity 6 / importance 1）；`--compare --label-source human --json` 已出四维报告，指标/样本/标注人/日期已写入 `docs/testing/test-cases/eval.md` §1、RTM 与 backlog TD-10；目标规模（如 summary 30~50、classification 100）分批达成中，dedup 金标缺正例待真实转载补充 |
| 2 | 配置仓库 `LLM_*` Secrets，手动触发 `llm-smoke` | P1 | 可选 job success 记录到 CI 文档 | ✅ 2026-12-22（run `50943342560`，workflow_dispatch `run_llm_smoke=true`；5 个 job 全部 success，`Optional real-LLM smoke` 走 `smoke_llm.py --skip-embedding`，三档模型均返回 `pong`，汇总 ok 3 / fail 0 / skipped 0；记录已写入 `docs/testing/test-strategy.md` §3） |
| 3 | 真实转载/同事件样本阈值校准 | P1 | `calibrate_thresholds.py` 输出扫描结果，人工确认后调整 `L4_DUPLICATE_THRESHOLD` / 事件阈值并更新版本/文档 | 待开始 |
| 4 | 快照清理任务（TD-D11） | P1 | 按 `S3_SNAPSHOT_RETENTION_DAYS=180` 清理对象存储快照；dry-run + 测试 | ✅ 2026-12-20（009） |
| 5 | 生产部署演练 | P1 | `.env.production` 配置 → `security_check.py` 无 error → prod compose 启动 → `readyz` ok → `seed_users.py --random` → 冒烟 | ✅ 2026-12-20（隔离项目 `ai-radar-prod-rehearsal`：生产覆盖启动、readyz 200/security 0 error、迁移 `0004_reddit_comments`、RBAC 401/403、强密码账号、备份恢复 28 表/2 用户；演练后已清理） |
| 6 | 持续运行性能样本（NFR-PERF-01） | P1 | `perf_report.py` 样本 ≥100 条后给出 P95 是否 ≤15 分钟的结论 | 进行中（待积累） |
| 7 | 前端容器镜像实测构建 | P1 | `docker compose --profile frontend build` 成功并记录 | ✅ 2026-12-20（镜像 `ai-radar-frontend:latest` 构建成功，容器启动 HTTP 200） |
| 8 | 订阅命中触发定向 `knowledge.reconcile`（TD-D24） | P2 | 订阅目标重大变化后知识条目更新并有测试 | ✅ 2026-12-20（010） |
| 9 | 更多信源按批接入（TD-14 余项） | P2 | 每批健康检查通过、fixtures、seed、`source_healthcheck` 报告 | ✅ 2026-12-20（011，7 源 7/7 ok；VentureBeat 429 暂缓） |
| 10 | 外部信号扩展 / 冲突召回 / 专题报告（TD-D22/D23/04） | P2/P3 | 各自变更记录与测试 | ✅ 2026-12-20（012 HF/Reddit；013 冲突召回；014 专题报告） |

## 风险

| 风险 | 应对 |
|---|---|
| 人工金标耗时且主观性 | 先做小规模双人复核，统一标注口径；未达标前不宣称准确率 |
| 真实模型成本 | 仅按需手动触发；使用三档路由与预算 |
| 生产配置遗漏 | 依赖启动安全门 fail-fast + `security_check.py` 清单 |
| 信源改版 | `structure_changed` 告警 + 每源 fixtures 回归 |

## 结束条件

P1 项全部完成或有明确接受记录；上线检查清单（[docs/development/deployment.md](../../docs/development/deployment.md)）逐项通过；本计划移入 `plans/archive/`。
