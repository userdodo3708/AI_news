# 非功能需求、数据层与工程项

状态快照来自 [traceability-matrix.md](../traceability-matrix.md)（2026-12-17 v3.9 + 2026-12-20 增量更新）。

## 1. 架构与约束类（NFR-ARC / TRACE / COMP / GOV）

| ID | 需求摘要 | 状态 | 落地/差距 |
|---|---|---|---|
| NFR-ARC-01 | Orchestrator 模型驱动 Agent Loop，Runtime 管执行/状态/权限/恢复 | 🟡 | Runtime Loop、工具白名单、预算步数已实现；运行期失败节点为新线程重跑，跨进程恢复联调待补 |
| NFR-ARC-02 | 状态流转只归 LangGraph，Agent Loop 只管单节点 | 🟡 | `app/graph` 与 `app/runtime` 边界明确；部分复杂节点仍在 Agent 内部编排，持续收敛 |
| NFR-ARC-03 | 统一知识数据层，专业 Agent 通过工具读写 | 🟡 | 数据层与各 Agent 已通过 `db/models` + 服务访问；工具化覆盖仍以内部调用为主 |
| NFR-ARC-04 | 断点恢复 | 🟡 | PostgresSaver + `agent_runs.checkpoint`；见 TD-D06 |
| NFR-ARC-05 | Celery 任务幂等 | ✅ | 幂等键/唯一约束/Redis 锁，见 [async-tasks.md](../../architecture/module-design/async-tasks.md) |
| NFR-TRACE-01 | 以事件而非文章计数 | ✅ | 事件合并后进入每日指标 |
| NFR-TRACE-02 | 摘要/要点/趋势结论/知识条目必须可回溯 | ✅ | 逐字证据校验、强制引用、趋势 evidence 非空 |
| NFR-TRACE-03 | 仅 T3/T4 事件「待证实」，不写事实知识 | ✅ | `verification_status=unverified` + Knowledge 规则 |
| NFR-TRACE-04 | 热度公式版本化 | 🟡 | `heat_v1` 已版本化落库；系数配置化与 `/meta/heat` 可查，但系数仍为代码内不可变 dataclass 默认值 |
| NFR-COMP-01 | 默认只存摘要与元数据，快照内部使用 | ✅ | `sources.store_full_text=false`；对象存储快照保留 180 天；快照清理任务已落地（维护任务每日 04:00 + 手动脚本，TD-D11 关闭 2026-12-20） |
| NFR-COMP-02 | robots/限速/UA；连续失败停用告警 | ✅ | 见 Collector |
| NFR-GOV-01 | 计划驱动，未定义事项先人工审核 | ✅ | [review-decisions.md](../../decisions/review-decisions.md)、`/plans`、`/changes` |

## 2. 成本、模型与可观测（NFR-COST / MODEL / OBS）

| ID | 需求摘要 | 状态 | 落地/差距 |
|---|---|---|---|
| NFR-COST-01 | 低价值内容小模型粗筛，高分才深度分析 | ✅ | 粗筛 1500 字/质量分 30；综合分阈值分流 |
| NFR-COST-02 | 每次任务设置 token 预算与最大步数 | ✅ | `agent_runs.token_budget/max_steps`；Runtime 硬限制 |
| NFR-COST-03 | 模型路由 | 🟡 | 三档配置化（small/medium/strong）；任务映射已落地，但部分摘要仍走小模型需按评估校准 |
| NFR-COST-04 | 成本可观测与上限控制 | 🟡 | token + `cost_usd`（`pricing_v2`，上限估算）+ Langfuse `cost_details`；未区分缓存命中/峰谷，单篇预算非硬中断 |
| NFR-MODEL-01 | Embedding 中英文混合检索，1024 维，换模型同步改字段并重建索引 | ✅ | bge-m3 本地 ONNX 1024 维；`reindex_embeddings.py` |
| NFR-OBS-01 | Langfuse Trace/Token/成本/评估 | 🟡 | 已接入并验证上报；看板与部分 span 按需补齐 |
| NFR-OBS-02 | 埋点先清单审核再并入规范 | ✅ | Q19 全部采纳 T-01~T-24 |
| NFR-OBS-03 | 埋点实施 | 🟡 | 必填 17 项落地；T-16 独立 span、T-21~T-24 按需 |

## 3. 质量、安全、部署与性能（NFR-QUAL / SEC / DEP / REL / PERF / TEST）

| ID | 需求摘要 | 状态 | 落地/差距 |
|---|---|---|---|
| NFR-QUAL-01 | 评估集与更换模型/提示词必须回归 | 🟡 | 六类任务脚本 + `--compare` + CI 门禁就绪；人工金标与完整规模待补 |
| NFR-QUAL-02 | 在线质量 `reviews` | ✅ | 事实/引用/去重/人工抽检 |
| NFR-QUAL-03 | 成功指标达成 | ⬜ | 仅有基线实测，尚无可宣称的正式达标结论（人工金标、样本量、压测不足） |
| NFR-SEC-01 | 认证、多用户与 RBAC | ✅ | JWT access/refresh + Argon2id + admin/editor/viewer |
| NFR-SEC-02 | 密钥环境变量注入、不入库 | ✅ | `.env` 不入库；生产启动安全检查与 `security_check.py` |
| NFR-DEP-01 | Docker Compose 部署 | ✅ | 默认/生产 compose 与 backend 镜像可用；前端容器镜像已于 2026-12-20 实测构建（`ai-radar-frontend:latest`，容器 HTTP 200） |
| NFR-REL-01 | 信源验证脚本与结构变化告警 | 🟡 | `source_healthcheck.py` 结构指纹/`structure_changed`、25 源 fixtures；第四批 7 源健康检查 7/7 ok（`docs/source-health-report-batch2.json`）；定时告警调度未接 Beat |
| NFR-PERF-01 | P95 端到端延迟 ≤ 15 分钟 | 🟡 | `perf_report.py` 可算 P50/P95/P99；当前样本不足 100 条 |
| NFR-TEST-01 | 信源解析单测、流水线集成、Agent 端到端回归 | ✅ | 350 passed（322 单元 + 28 DB）；真实模型 E2E 手工触发 |

## 4. 数据层（DATA-01~04）

- DATA-01：27 张业务表 `schema.sql` ✅
- DATA-02：评审增补 S1~S10 合入 ✅（S7/S8 不改 schema：应用层 jieba 写 `tsv`、快照失败保留 raw_meta 降级）
- DATA-03：SQLAlchemy 模型与 schema 一致，`Vector(1024)` 统一 ✅
- DATA-04：`init_db.py` / Alembic 基线 + 0002/0003 迁移 ✅

## 5. 阶段 0 工程项（DEV-01~08）

全部 ✅：评审 Q1~Q18、仓库骨架、Compose、健康检查、信源种子、LLM/Embedding 冒烟、Next.js 脚手架、CI 实跑（run `50058138820` 与 `50065857290`）。
