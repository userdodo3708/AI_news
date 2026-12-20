# 模块/需求改动设计与技术影响分析（docs/changes）

## 定位

`docs/changes/` 沉淀 **已经发生或正在进行的模块级/需求级改动的设计与技术影响分析**，属于长期技术知识；与根目录 `/changes` 的分工：

| 位置 | 关注点 | 生命周期 |
|---|---|---|
| `/changes/active\|completed\|archive/NNN-slug/` | 过程跟踪：proposal、design、tasks、test-plan、状态 | 变更完成/废弃后移动目录 |
| `docs/changes/NNN-*.md` | 结果知识：改了什么、为什么这么设计、影响了哪些表/接口/任务/配置、如何验证、遗留什么 | 长期保留，不删除 |

## 内容要求

每份文档至少包含：

1. **背景与目标**：对应需求 ID / 变更编号。
2. **技术方案**：新增/修改的模块与关键流程。
3. **影响分析**：数据库表/迁移、API、Celery 任务/调度、配置与版本号、前端页面、性能与成本、安全与合规。
4. **兼容与降级**：数据兼容、开关/回退、失败降级路径。
5. **验证证据**：测试命令、用例数、实测结果（真实模型/数据库）。
6. **遗留与后续**：关联 TD-* 与技术债。

## 索引

| 文档 | 主题 |
|---|---|
| [001-analyst-pipeline.md](001-analyst-pipeline.md) | 一期分析流水线：粗筛、忠实摘要与证据、评分、分块向量化、L4 去重 |
| [002-knowledge-event-graph.md](002-knowledge-event-graph.md) | 二期 Knowledge Agent：事件归并、主题、实体归一、知识四状态与待证实 |
| [003-trend-heat-signals.md](003-trend-heat-signals.md) | 二期 Trend Agent：外部信号、`heat_v1` 指标、四类信号与证据化解读 |
| [004-interpretation-recommendations.md](004-interpretation-recommendations.md) | 单条资讯解读与重点推荐（FR-RPT-01） |
| [005-subscriptions-notifications.md](005-subscriptions-notifications.md) | 订阅匹配、频率闸门、三通道通知与重试 |
| [006-auth-rbac.md](006-auth-rbac.md) | 认证与 RBAC |
| [007-cost-pricing.md](007-cost-pricing.md) | 模型单价表与 `cost_usd` 口径 |
| [008-p1-quality-baseline.md](008-p1-quality-baseline.md) | P1 质量基线：信源样本/Playwright、评估金标、多 chunk 判重、实体向量合并、话题发现、阈值校准 |
| [009-docs-structure-normalization.md](009-docs-structure-normalization.md) | 文档结构规范化（docs/plans/changes 分层治理） |
| [010-snapshot-retention-cleanup.md](010-snapshot-retention-cleanup.md) | 快照保留期清理（TD-D11）：对象删除、维护任务/脚本、dry-run 与审计 |
| [011-subscription-targeted-reconcile.md](011-subscription-targeted-reconcile.md) | 订阅命中触发定向知识复核（TD-D24）：目标传递、任务注入与定向 reconcile |
| [012-more-sources-batch2.md](012-more-sources-batch2.md) | 第四批 7 个扩展信源（TD-14 余项）：健康检查、fixtures、seed |
| [013-external-signals-expansion.md](013-external-signals-expansion.md) | 外部信号扩展 HF/Reddit（TD-D22）与 `0004_reddit_comments` |
| [014-knowledge-conflict-recall.md](014-knowledge-conflict-recall.md) | 知识冲突向量召回与 LLM 判定（TD-D23） |
| [015-topic-report.md](015-topic-report.md) | 专题报告模板与 LLM 编辑摘要（TD-04） |
