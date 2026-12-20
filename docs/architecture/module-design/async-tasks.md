# 模块设计：异步任务（Celery + Redis + Beat）

> 代码：`backend/app/workers/celery_app.py`、`backend/app/workers/tasks/*.py`。

## 1. 队列与路由

| 队列 | 任务模块 | 用途 |
|---|---|---|
| `orchestration`（默认） | `tasks/orchestration.py` | `execute_agent_run`（LangGraph 驱动） |
| `collect` | `tasks/collect.py` | `dispatch_due_sources`、单源采集 |
| `analyze` | `tasks/analyze.py` | 文档分析批次 |
| `knowledge` | `tasks/knowledge.py` | 知识入库、复核、话题发现 |
| `trend` | `tasks/trend.py` | 指标、信号、外部信号、周趋势 |
| `report` | `tasks/report.py` | 日报、周报 |
| `maintenance` | `tasks/maintenance.py` | 维护任务：快照保留期清理 `cleanup_snapshots`（TD-D11；由 `worker-collect` 的 `-Q ... maintenance` 消费） |

订阅任务注册在 `include` 中（`tasks/subscriptions.py`），经默认队列或配置路由执行。

通用配置：时区 `Asia/Shanghai`、`enable_utc=True`、`task_acks_late=True`、`task_reject_on_worker_lost=True`、`worker_prefetch_multiplier=1`。

## 2. 定时调度表（Beat，13 项）

| 名称 | 任务 | 频率 |
|---|---|---|
| `dispatch-due-sources` | `collect.dispatch_due_sources` | 每 5 分钟 |
| `ingest-knowledge` | `knowledge.ingest_pending` | 每 30 分钟 |
| `compute-daily-metrics` | `trend.compute_daily_metrics` | 每日 00:30 |
| `detect-daily-trends` | `trend.detect_daily_trends` | 每日 01:00 |
| `capture-external-signals` | `trend.capture_external_signals` | 每日 01:30 |
| `discover-topics` | `knowledge.discover_topics` | 每日 02:30 |
| `knowledge-reconcile` | `knowledge.reconcile` | 每日 03:00 |
| `daily-brief` | `report.generate_daily_report` | 每日 07:30 |
| `weekly-trends` | `trend.weekly_trends` | 周一 07:00 |
| `weekly-report` | `report.generate_weekly_report` | 周一 07:30 |
| `match-subscriptions` | `subscriptions.match_subscriptions` | 每 600 秒 |
| `deliver-notifications` | `subscriptions.deliver_notifications` | 每 120 秒 |
| `cleanup-snapshots` | `maintenance.cleanup_snapshots` | 每日 04:00 |

## 3. 幂等设计

| 任务 | 幂等键/去重方式 |
|---|---|
| `execute_agent_run(run_id)` | 检查 `agent_runs.status`；LangGraph 检查点；`agent_steps(run_id, step_no)` 唯一 |
| `dispatch_due_sources` | 到期判断；Redis 锁 `lock:collect:{source_id}` 防同源并发 |
| 单源采集 | 已有 running `crawl_runs` 检查；`raw_documents.url_hash` 唯一 + `ON CONFLICT DO NOTHING` |
| 文档分析 | `articles.raw_document_id` 唯一，已存在则跳过 |
| 分块向量 | `article_chunks(article_id, chunk_index)` 唯一 upsert |
| 知识入库 | 文章已有 `event_id` 跳过；知识条目查找已有 |
| 每日指标 | 按主键 upsert，可回溯重算 14 天 |
| 趋势信号 | 同 `(trend_type, target, period)` 先删后写/更新 |
| 报告生成 | 同类型/周期/主题已有非 rejected 报告则跳过（可 force） |
| 通知投递 | `notifications.status/sent_at` 判断；`attempt_count` 上限 `notification_max_attempts=3` |
| 订阅匹配 | `(subscription_id, article_id)` 去重 + 频率闸门；新通知触发定向复核，重复轮次不重复触发 |
| 快照清理 | 仅处理 `snapshot_path IS NOT NULL` 且超期的记录，删除成功后清空路径并写 `raw_meta.snapshot_cleanup`；失败保留路径下次重试；对象不存在视为成功 |

## 4. 失败处理

- 任务异常记录到 `crawl_runs.error` / `agent_runs.errors` / `notifications.error`；关键失败触发 `services/alerts.py`。
- LLM 调用内部重试（网络、429、5xx）指数退避；写工具/写操作不自动重试。
- 认证与数据库连接失败等配置类错误应快速失败，不无限重试。
