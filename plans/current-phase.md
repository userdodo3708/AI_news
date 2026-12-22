# 当前阶段状态（Current Phase）

> 最后更新：2026-12-22
> 依据：最近提交 `bb25cd4`（首批人工金标 docs）、CI run `50943342560`（2026-12-22 手动触发含 `llm-smoke`）、`plans/archive/progress-2026-12-17.md`、`docs/requirements/traceability-matrix.md` v3.9。

## 1. 当前定位

阶段 0~3 的功能范围已全部落地，当前处于 **阶段 4：上线准备与持续质量**（见 [active/phase-04-release-readiness.md](active/phase-04-release-readiness.md)）。系统定位为「功能验收版/内部试用版」，尚未达到对外生产上线状态。

## 2. 已达成基线（2026-12-20）

| 项 | 状态 |
|---|---|
| 需求追踪矩阵（95 行） | ✅ 78 / 🟡 16 / ⬜ 1 |
| 测试 | 350 passed（322 单元 + 28 DB 集成） |
| 静态检查 | ruff 通过；前端 `typecheck` + `build` 通过（16 路由） |
| CI | GitHub Actions 5 job；最新 run `50943342560`（2026-12-22 手动触发，350 passed + 前端构建 + compose 校验 + 可选 `llm-smoke` 真实模型三档通过）5 job 全部 success |
| 信源 | 配置 25 个（15 一期 + 3 政策 + 第四批 7 扩展）；25 源 fixtures；第四批健康 7/7 ok |
| 认证 | JWT + Argon2id + admin/editor/viewer RBAC |
| 成本 | `pricing_v2`、`cost_usd` 归集与 Langfuse `cost_details` |
| 生产安全 | `docker-compose.prod.yml` scram-sha-256、启动安全门、`security_check.py` |
| 评估 | 六类任务、批次对比、CI 门禁、`label_source` 标注流程；首批人工金标 64 条（2026-12-22，标注人 userdodo3708） |

## 3. 已完成的关键交付

- 采集与解析：25 源（含第四批 7 源）、robots/限速/UA、连续失败停用、L1~L3 去重、快照、站点选择器/编码/分页/Playwright 降级。
- 分析与评分：粗筛、分类、忠实摘要+逐字证据、实体关系、`scoring_v1`、分块向量化、L4 多 chunk 判重。
- 知识沉淀：事件归并、主题（含 BERTopic/TF-IDF 候选话题）、实体向量+LLM 合并、知识四状态、待证实规则。
- 趋势：外部信号、`heat_v1` 每日指标、四类信号、证据化解读、周趋势。
- 报告与审核：日报/周报/单条解读、重点推荐、编号引用、Reviewer（citation/dedup/fact）、人工审核发布。
- 订阅与通知：四类目标、分数与频率闸门、站内/邮件/Webhook（HMAC + 重试）。
- 平台：LangGraph 编排+检查点、Runtime Loop、Celery Beat 13 项、MCP 只读 5 工具、前端 16 路由、部署运维手册；前端容器镜像 `ai-radar-frontend:latest` 已实测构建（2026-12-20）。
- 阶段 4（2026-12-20）：生产部署演练通过（隔离项目 `ai-radar-prod-rehearsal`：生产覆盖 compose + scram-sha-256 启动、`/readyz` 200 且 security errors=0、迁移 `0004_reddit_comments`、强密码账号与 RBAC 401/403、备份恢复 28 表/2 用户）；快照保留期清理（TD-D11：维护任务每日 04:00 + CLI dry-run/执行）；订阅命中触发定向知识复核（TD-D24：`knowledge.reconcile_targets` + 定向 reconcile）；第四批 7 信源（健康 7/7 ok + fixtures）；外部信号扩展 HF/Reddit（迁移 `0004_reddit_comments`）；知识冲突向量召回 + LLM 判定；专题报告 + LLM 编辑摘要。

## 4. 进行中 / 下一步

| 优先级 | 事项 | 说明 |
|---|---|---|
| P1 | 人工金标复核（TD-10 余项） | 首批 64 条已入库（2026-12-22）；继续按目标规模扩量并补 dedup 正例，达标后 CI 门禁切 `--label-source human` |
| P1 | ~~真实模型冒烟~~ | ✅ 2026-12-22 已配置 Repository secrets 并手动触发 `llm-smoke`（run `50943342560`，三档 `ok 3 / fail 0 / skipped 0`） |
| P1 | 阈值校准结论 | 在真实转载/同事件样本运行 `calibrate_thresholds.py`，人工确认后再改默认值 |
| P1 | 性能统计补样本（NFR-PERF-01） | 持续调度积累 ≥100 条样本后评估 P95 目标 |
| P2 | 更多信源接入（TD-14 余项） | 继续按批健康检查 + fixtures；VentureBeat AI 因 429 暂缓重试 |
| P2 | 其余外部信号与日报/周报 LLM 编辑视角 | `arxiv_citations` 等未实现；专题报告已完成，日报/周报保持确定性模板 |

## 5. 已知限制（摘要）

- 本地 PG 为 trust；生产需 `docker-compose.prod.yml` + 强密码。
- 开发默认账号 `admin` / `user001` 密码 `123456`（生产不会生成弱密码）。
- 读接口公开，写接口/审核/发布/订阅通知/问答需登录。
- `/qa?stream=true` 为整段 delta 非 token 级；成本为保守上限估算；单篇预算非硬中断。
- Embedding 换模型/路径必须 `reindex_embeddings.py`。

## 6. 相关文档

- 技术债台账：[backlog.md](backlog.md)
- 需求状态：[traceability-matrix.md](../docs/requirements/traceability-matrix.md)
- 完整历史进度：[progress-2026-12-17.md](archive/progress-2026-12-17.md)
- 完成度报告：[completion-report-2026-12-17.md](archive/completion-report-2026-12-17.md)
