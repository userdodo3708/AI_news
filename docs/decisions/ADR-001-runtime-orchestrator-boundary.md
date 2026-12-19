# ADR-001：Orchestrator 模型驱动 + Runtime 管理 + LangGraph 管节点间状态

- 状态：Accepted
- 日期：2026-12-14
- 关联：NFR-ARC-01、NFR-ARC-02、FR-RUN-01~03、`plans/archive/development-plan-v0.5.md` §2.2 / §6.1

## 背景

系统由 Orchestrator 与多个专业 Agent 组成。若让 Agent Loop 自己决定图跳转、又在数据库中另存一份流程状态，会出现双写状态、恢复不一致、难以审计的问题。项目约束明确：状态流转由 LangGraph 负责，Agent Loop 只负责单个节点内的推理与工具调用；Orchestrator 使用模型驱动的 Agent Loop，外围由 Runtime 管理执行、状态、工具权限和恢复机制。

## 决策

1. **LangGraph（`app/graph/`）** 负责节点间状态：`plan → execute → human_review → finalize`，并行执行就绪节点，`interrupt` 人工中断，PostgresSaver 检查点。
2. **Runtime（`app/runtime/`）** 负责单节点执行：Agent Loop、token 预算与最大步数、工具白名单、只读/写重试、JSON 纠正、上下文压缩、`agent_steps` 审计、Langfuse 埋点。
3. **Orchestrator（`app/agents/orchestrator.py`）** 负责意图识别与计划 DAG：常见意图走确定性模板，模板未命中时用强模型 Agent Loop + 只读工具生成 `Plan`（Pydantic 校验、防环）。
4. **专业 Agent** 实现 `run(ctx, action, **params)`，只做本节点业务，读取 `ctx.db`，不管理图状态。
5. 运行时失败或人工 `resume` 通过 `POST /runs/{id}/resume` 驱动；`agent_runs.checkpoint` 保存状态摘要供查询。

## 备选方案

- 纯 ReAct Agent 自主编排：灵活但不可控、成本高、难以复现和人工抽检，不采用。
- 纯 Airflow/任务队列编排：缺少中断—恢复与节点内 LLM 上下文衔接，不采用。

## 影响

- 代码分层清晰：`graph` ↔ `runtime` ↔ `agents` ↔ `services`。
- 需要保证 `radar_state` 与 `agent_runs.checkpoint` 一致；跨进程 resume 联调是遗留项（TD-D06）。
- 新增 Agent 必须注册 Registry、扩展 `AgentName`、在 Orchestrator 模板声明动作。

## 验证

`tests/unit/test_runtime_loop.py`、`tests/unit/test_orchestrator.py`、`tests/integration/test_phase1_db.py`（approve/reject 恢复）。
