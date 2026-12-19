# AI Radar 项目路线图（Roadmap）

> 最后更新：2026-12-19。需求依据：[docs/requirements/overview.md](../docs/requirements/overview.md)；排期与评审原始记录：[plans/archive/implementation-plan-v1.5.md](archive/implementation-plan-v1.5.md)。

## 阶段总览

| 阶段 | 目标 | 版本 | 状态 | 计划/归档 |
|---|---|---|---|---|
| 阶段 0 | 前置确认与工程地基（评审 S1~S10、Compose、27 表、15 信源、CI 基线） | v1.0 | ✅ 已完成 | [phase-00-foundation.md](archive/phase-00-foundation.md) |
| 阶段 1 | 一期 MVP：采集去重 → 分析评分 → 入库 → 检索问答 → 每日简报 → 审核 | v1.0 | ✅ 核心完成 | [phase-01-mvp.md](archive/phase-01-mvp.md) |
| 阶段 2 | 二期：事件聚类、知识沉淀、趋势看板、周报、评估扩展、单条解读与重点推荐 | v2.0 | ✅ 核心完成 | [phase-02-knowledge-trend.md](archive/phase-02-knowledge-trend.md) |
| 阶段 3 | 三期：订阅通知、图谱、政策信源、MCP、部署手册；P1 上线前收口与质量基线 | v3.0 | ✅ 核心完成 | [phase-03-subscription-graph-policy-mcp.md](archive/phase-03-subscription-graph-policy-mcp.md) |
| 阶段 4 | 上线准备与持续质量：人工金标、生产部署验证、性能压测、余项补齐 | 待定 | 🟡 进行中 | [phase-04-release-readiness.md](active/phase-04-release-readiness.md) |

## 长期方向（P2/P3 待排期）

- 更多信源按批接入（每批先健康检查再启用，补 fixtures）。
- 外部信号扩展（HF/Reddit 等）。
- 订阅命中触发定向知识复核（FR-SUB-03）。
- 知识冲突召回增强（表述差异大的冲突检测）。
- 专题报告与 LLM 编辑视角。
- 快照清理任务、token 级 SSE、用户级通知静音。
- 前端容器镜像实测构建；更多端到端自动化。

## 路线原则

1. 每个阶段以可运行、可回归、可审核为完成标准（DoD），未达标项登记到 [backlog.md](backlog.md) 而不是隐含延期。
2. 架构层面改变必须先写 ADR（`docs/decisions/`），再进入阶段计划。
3. 每个阶段拆分为 `changes/active/` 中的变更记录，完成即归档并更新 `CHANGELOG.md`。
4. 不编造未确认的需求：新增需求先更新 `docs/requirements/`，存在待决问题登记到 `docs/decisions/review-decisions.md` 走人工确认。
