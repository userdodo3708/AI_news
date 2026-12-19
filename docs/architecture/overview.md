# 系统架构总览

> 反向解读基线：2026-12-17 代码与文档（commit `a241e1c`）。本文件说明「系统是什么形状」；细节见各子文档。

## 架构一句话

**Research Orchestrator + 多个专业 Worker Agent + 共享知识数据层**：FastAPI 接收用户/定时/订阅触发，Orchestrator 产出任务 DAG，LangGraph 负责节点间状态流转与人工中断，Runtime 的 Agent Loop 负责单节点内的推理与工具调用，专业 Agent 通过统一数据层读写 PostgreSQL + pgvector + 对象存储，Langfuse 负责可观测性。

## 架构图

```text
用户指令 / 定时任务（Celery Beat）/ 订阅触发
        │
   FastAPI (/api/v1/*)  ← JWT + RBAC（admin / editor / viewer）
        │  创建 agent_runs，投递 Celery 队列
        ▼
Research Orchestrator（意图识别 · 模板/LLM 规划 · DAG 校验）
        │
   LangGraph（plan → execute → human_review(interrupt) → finalize）
        │  节点间状态、检查点（PostgresSaver）、并行执行就绪节点
        ├── Runtime Agent Loop（预算 · 最大步数 · 工具白名单 · JSON 纠正 · 上下文压缩 · 步骤审计）
        ├── Collector Agent   多源抓取、正文提取、L1~L3 去重
        ├── Analyst Agent     粗筛、分类、摘要与证据、实体关系、评分、分块向量化、L4 去重
        ├── Knowledge Agent   事件归并、主题归并、实体归一、知识四状态、待证实规则
        ├── Trend Agent       外部信号、每日指标、四类信号、证据化解读、话题发现
        ├── Report Agent      日报/周报/单条解读/问答（编号引用）
        └── Reviewer Agent    引用核查、证据定位、去重校验、LLM 事实核查
        │
PostgreSQL 16 + pgvector（27 张业务表 + LangGraph 检查点表）
对象存储（S3/MinIO，内部快照）  Redis（Celery broker + 锁）
Langfuse（Trace / Token / 成本 / 评估 score）
        │
Next.js 15 前端（16 条路由，Ant Design 5 + TanStack Query + ECharts）
```

## 数据流

```text
sources ─▶ crawl_runs ─▶ raw_documents（L1 URL / L2 内容哈希 / L3 SimHash）
   ─▶ articles（粗筛 / 分类 / 忠实摘要 / 评分 / L4 多 chunk 向量判重）
   ─▶ article_chunks（800 字分块 + 1024 维向量 + jieba tsv）
   ─▶ events（余弦 0.85 + 标题/实体重叠归并，T1 优先 canonical）
   ─▶ entities / topics（实体关系、tag→topic、候选话题发现）
   ─▶ knowledge_items + knowledge_citations（四状态，强制引用）
   ─▶ external_signals / topic_metrics_daily / entity_metrics_daily / trend_signals
   ─▶ reports + report_citations（Reviewer 校验 + 人工审核发布）
   ─▶ subscriptions / notifications
```

## 关键边界（不可混淆）

| 关注点 | 归属 | 禁止 |
|---|---|---|
| 节点间状态流转、检查点、人工中断、并行 | `backend/app/graph/`（LangGraph） | 在 Agent Loop 或数据库字段里重复维护同一份编排状态 |
| 单节点推理、工具调用、步数/预算/重试 | `backend/app/runtime/`（Agent Loop） | 在 Loop 内决定下一个图节点 |
| 业务编排（抓取流程、事件归并、报告生成） | `backend/app/agents/` | 把业务规则写进 API 路由或模型提示词之外的黑盒 |
| 可复用领域逻辑（检索、评分、热度、订阅、评估） | `backend/app/services/` | 在 Agent 中复制一份实现 |
| 参数校验与序列化、鉴权依赖 | `backend/app/api/v1/` | 在路由里写复杂业务逻辑 |
| 数据访问 | `backend/app/db/models.py` + `app/db/session.py` | 绕过模型手写 SQL 修改结构（迁移除外） |
| 配置、密钥、版本化参数 | `backend/app/core/config.py` + 环境变量 | 代码中硬编码密钥、模型名、单价 |
| 异步调度 | `backend/app/workers/`（Celery + Beat） | 在请求线程里做长耗时抓取/LLM 调用（除同步单条解读与问答） |

## 质量与合规横切面

- **证据链**：摘要要点逐字证据校验（`pipeline/evidence.py`）；知识强制 citation；趋势信号 evidence 非空；报告 `[n]` ↔ `report_citations`。
- **来源分级**：T1/T2/T3/T4 权重 1.0/0.7/0.5/0.4；仅 T3/T4 事件 `unverified`。
- **成本**：三档模型路由 + token 预算 + 步数上限 + `cost_usd`（`pricing_v2`）+ Langfuse。
- **安全**：Argon2id + JWT + RBAC；生产启动安全检查（JWT/CORS/DB 密码/Webhook/S3/初始密码）。
- **可观测**：`agent_runs` / `agent_steps` 落库 + Langfuse T-01~T-24。

## 子文档

- [system-architecture.md](system-architecture.md) — 分层、模块关系、请求时序
- [backend.md](backend.md) — 后端目录、模块依赖、数据层与配置
- [frontend.md](frontend.md) — 前端路由、数据获取、认证
- [project-structure.md](project-structure.md) — 完整目录树及目录职责（含规范与现状映射）
- [module-design/](module-design/) — 各模块详细设计
