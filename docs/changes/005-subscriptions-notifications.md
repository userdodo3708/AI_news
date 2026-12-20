# 005 订阅匹配与三通道通知

- 关联：`/changes/completed/004-phase3-subscription-graph-policy-mcp/`；需求 FR-SUB-01~03、NFR-SEC-01（数据归属）；Q12/Q18
- 时间：2026-12-16（按用户隔离 2026-12-17）

## 背景与目标

用户订阅主题/实体/关键词/信源，有新进展且分数达标时按频率推送（站内/邮件/Webhook），保证去重、可重试、按用户隔离。

## 技术方案

1. **订阅校验**（`services/subscriptions.validate_subscription_payload`）：`target_type ∈ topic|entity|source|keyword`，对应目标必填；`min_score` 缺省 60（显式 0 生效）；`channel ∈ in_app|email|webhook`；`frequency ∈ realtime|daily|weekly`。
2. **匹配**（`article_matches` / `match_and_notify`）：回看 `subscription_scan_days=2`；目标命中 + `final_score ≥ min_score` + 频率闸门（realtime/daily 24h/weekly 7d）+ `(subscription_id, article_id)` 去重；写 `notifications`。
3. **投递**（`deliver_pending`）：站内直接 `sent`；SMTP 未配置记 `failed` 不阻断站内；Webhook POST JSON 带 `X-AI-Radar-Signature: sha256=<hmac>`，失败记 `error`、`attempt_count+1`，退避 `notification_retry_backoff_seconds=5`，达 `notification_max_attempts=3` 不再重试。
4. **调度**：Beat `match-subscriptions` 每 600s、`deliver-notifications` 每 120s；手动 `POST /subscriptions/run`。
5. **API/前端**：`/subscriptions` CRUD + run（viewer 本人/ admin 全部；run 需 editor+）；`/notifications` 列表与批量已读；前端 `/subscriptions`、`/notifications`。

## 影响分析

- 表：`subscriptions`、`notifications`（S1、S10）。
- 配置：`SUBSCRIPTION_SCAN_DAYS`、`NOTIFICATION_MAX_ATTEMPTS`、`NOTIFICATION_RETRY_BACKOFF_SECONDS`、`WEBHOOK_URL`、`WEBHOOK_SIGNING_SECRET`、`SMTP_*`。
- 安全：Webhook 签名；订阅归属隔离；生产配置 WEBHOOK_URL 必须有签名密钥。

## 验证证据

- 单元：`test_subscriptions_utils.py`。
- 集成：`test_phase3_db.py`（第二轮 `skipped_duplicate ≥ 1`；Webhook 500 → failed、attempt_count=1；达到上限跳过）。
- 实测：`/subscriptions/run` 返回 `matched=2/created=2/sent=2`。

## 遗留

- ~~订阅命中未触发定向 `knowledge.reconcile`（FR-SUB-03 🟡 / TD-D24）~~ → 2026-12-20 关闭（见 [011-subscription-targeted-reconcile.md](011-subscription-targeted-reconcile.md)）。
- 通知 payload 动态拼装未持久化；无用户级静音时段；Webhook 地址/密钥为全局配置。
