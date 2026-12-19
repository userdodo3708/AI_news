# ADR-008：PostgresSaver 检查点与 Celery 任务幂等

- 状态：Accepted
- 日期：2026-12-14
- 关联：NFR-ARC-04、NFR-ARC-05、FR-RUN-03、关键设计决策 6、TD-D06

## 背景

Agent 任务链路长（采集→分析→知识→趋势→报告）、涉及外部调用与人工审核中断，失败后需可恢复且重试不产生重复数据。Celery 的 at-least-once 投递要求任务幂等。

## 决策

1. **LangGraph 检查点**：`checkpointer_backend` 默认 `postgres`，使用 `langgraph-checkpoint-postgres`（PostgresSaver）持久化图状态；`agent_runs.checkpoint` 保存状态摘要；`human_review` 通过 `interrupt()` 挂起，`POST /runs/{id}/resume` 恢复。
2. **Celery 可靠性配置**：`task_acks_late=True`、`task_reject_on_worker_lost=True`、`worker_prefetch_multiplier=1`，时区 `Asia/Shanghai`。
3. **幂等键**：
   - 运行：`run_id` 即图 thread_id；`agent_steps(run_id, step_no)` 唯一；
   - 采集：`raw_documents.url_hash` 唯一 + `ON CONFLICT DO NOTHING`；同源 Redis 锁 `lock:collect:{source_id}`；
   - 分析：`articles.raw_document_id` 唯一；`article_chunks(article_id, chunk_index)` 唯一；
   - 指标/信号：主键 upsert 或按周期先删后写；
   - 通知：状态机 + `(subscription_id, article_id)` 去重 + `attempt_count` 上限；
   - 报告：同类型/周期/主题已有非 rejected 报告则跳过。
4. 失败后当前按「新线程/新 run 重跑」处理；跨进程从中间节点 resume 的联调为遗留项（TD-D06）。

## 影响

- 需要在 `checkpointer_backend=memory`（测试）与 `postgres`（运行）两种模式间保持接口一致。
- 检查点表由 PostgresSaver 管理，迁移时注意与业务表隔离。

## 验证

`tests/unit/test_runtime_loop.py`、`tests/integration/test_phase1_db.py`（人工审核 approve/reject 恢复）、`test_phase3_db.py`（通知重试与去重）。
