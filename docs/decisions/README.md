# 架构决策记录（ADR）

> 规则：**只有架构层面的改变才新增或修改 ADR**（模块边界、状态管理、存储与检索方案、事件/知识模型、安全方案、关键外部依赖、不可逆的工程治理约定）。普通功能改动、缺陷修复、参数微调写到 `/docs/changes/` 与 `/changes/`。
>
> 已被取代的 ADR 不删除：状态改为 `Superseded by ADR-NNN`，并写明新决策。

## ADR 索引

| 编号 | 标题 | 状态 | 日期 |
|---|---|---|---|
| [ADR-001](ADR-001-runtime-orchestrator-boundary.md) | Orchestrator 模型驱动 + Runtime 管理 + LangGraph 管节点间状态 | Accepted | 2026-12-14 |
| [ADR-002](ADR-002-event-based-heat-versioning.md) | 以事件为计数单位与热度公式版本化 | Accepted | 2026-12-14 |
| [ADR-003](ADR-003-evidence-knowledge-status.md) | 证据可回溯、知识四状态与 T3/T4 待证实规则 | Accepted | 2026-12-14 |
| [ADR-004](ADR-004-four-level-dedup.md) | 四级去重（URL/内容哈希/SimHash/向量）与多 chunk 判重 | Accepted（L4 于 2026-12-17 升级） | 2026-12-14 |
| [ADR-005](ADR-005-model-routing-cost.md) | 三档模型路由、token 预算与成本单价版本化 | Accepted | 2026-12-14 |
| [ADR-006](ADR-006-embedding-local-onnx.md) | Embedding 采用本地 ONNX bge-m3（1024 维）与统一重建 | Accepted（2026-12-16 切换本地 ONNX） | 2026-12-14 |
| [ADR-007](ADR-007-source-tiers-compliance.md) | 信源四级分层与抓取合规硬约束 | Accepted | 2026-12-14 |
| [ADR-008](ADR-008-checkpoint-idempotency.md) | PostgresSaver 检查点与 Celery 任务幂等 | Accepted | 2026-12-14 |
| [ADR-009](ADR-009-auth-rbac.md) | 内置 JWT + Argon2id + admin/editor/viewer RBAC | Accepted | 2026-12-17 |
| [ADR-010](ADR-010-mcp-readonly.md) | MCP Server 仅暴露只读工具 | Accepted | 2026-12-16 |
| [ADR-011](ADR-011-eval-batch-gate.md) | 评估批次、标注来源与 CI 回归门禁 | Accepted | 2026-12-17 |
| [ADR-012](ADR-012-production-security-gate.md) | 生产环境安全配置启动门与弱密码治理 | Accepted | 2026-12-17 |
| [ADR-013](ADR-013-doc-governance.md) | 文档分层治理：docs / plans / changes 职责边界 | Accepted | 2026-12-19 |

## 评审决议

人工评审 Q1~Q20 记录在 [review-decisions.md](review-decisions.md)；其中 Q6（认证）、Q8（Langfuse）、Q13（前端技术）、Q15（时区）、Q19（轨迹埋点）、Q20（GitHub API）等直接影响了上表决策。

## 新增 ADR 模板

```markdown
# ADR-NNN：标题

- 状态：Proposed | Accepted | Superseded by ADR-NNN | Deprecated
- 日期：YYYY-MM-DD
- 关联：需求 ID / 变更目录 / 相关 ADR

## 背景
## 决策
## 备选方案与取舍
## 影响（代码、数据、运维、安全、测试）
## 验证与回滚
```
