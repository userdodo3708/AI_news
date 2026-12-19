# 功能需求拆分（Features）

按能力域拆分的需求说明。每条需求使用追踪矩阵中的稳定 ID（`FR-*` / `NFR-*` / `DATA-*` / `DEV-*`），状态以 [traceability-matrix.md](../traceability-matrix.md) 为准。

| 文档 | 覆盖需求 | 对应代码 |
|---|---|---|
| [collector.md](collector.md) | FR-COL-01~06 | `backend/app/collectors/`、`app/agents/collector.py`、`app/workers/tasks/collect.py` |
| [analyst.md](analyst.md) | FR-ANA-01~05 | `backend/app/agents/analyst.py`、`app/prompts/analyst.py`、`app/pipeline/`、`app/services/scoring.py` |
| [knowledge.md](knowledge.md) | FR-KB-01~07 | `backend/app/agents/knowledge.py`、`app/services/search.py`、`app/prompts/knowledge.py` |
| [trend.md](trend.md) | FR-TRD-01~04 | `backend/app/agents/trend.py`、`app/services/heat.py`、`app/services/trends.py`、`app/services/topic_discovery.py` |
| [report.md](report.md) | FR-RPT-01~04 | `backend/app/agents/report.py`、`app/services/interpretation.py`、`app/services/recommendations.py`、`app/prompts/report.py` |
| [subscription.md](subscription.md) | FR-SUB-01~03 | `backend/app/services/subscriptions.py`、`app/workers/tasks/subscriptions.py` |
| [runtime-and-api.md](runtime-and-api.md) | FR-RUN-01~03、FR-API-01~08、FR-QA-01~04、FR-FE-01~10 | `app/runtime/`、`app/graph/`、`app/agents/`、`app/api/v1/`、`frontend/src/app/` |
| [non-functional.md](non-functional.md) | NFR-*、DATA-*、DEV-* | 全仓库 |

## 需求条目状态约定

- ✅ 已实现并验证
- 🟡 部分完成/有已知差距（必须在 backlog 或本文档注明）
- ⬜ 未开始
- ⏸ 暂停

任何需求新增/变更，先更新版本需求文档（`v1.0/v2.0/v3.0` 或新版本），再更新本目录拆分与追踪矩阵。
