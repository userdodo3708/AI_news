# API：订阅与通知

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/subscriptions` | viewer+ | 订阅列表（`active`、`limit`；非 admin 仅本人） |
| POST | `/api/v1/subscriptions` | viewer+ | 创建订阅 |
| PATCH | `/api/v1/subscriptions/{subscription_id}` | viewer+（本人或 admin） | 修改订阅（如 `active`） |
| DELETE | `/api/v1/subscriptions/{subscription_id}` | viewer+（本人或 admin） | 删除订阅 |
| POST | `/api/v1/subscriptions/run` | editor+ | 立即匹配并投递一轮；若有新通知则投递定向 `knowledge.reconcile_targets` 任务 |
| GET | `/api/v1/notifications` | viewer+ | 通知列表（`unread_only` / `unread`、limit） |
| POST | `/api/v1/notifications/read` | viewer+ | 批量标记已读 `{"ids":[1,2]}` |

## 创建订阅

```json
{
  "target_type": "keyword",
  "keyword_query": "agent memory",
  "min_score": 60,
  "channel": "in_app",
  "frequency": "realtime",
  "active": true
}
```

- `target_type ∈ topic|entity|source|keyword`；前三种需提供对应 `topic_id` / `entity_id` / `source_id`，`keyword` 需 `keyword_query`。
- `channel ∈ in_app|email|webhook`；`frequency ∈ realtime|daily|weekly`。
- `min_score` 缺省 60，显式传 0 生效（不会被默认值覆盖）。

## 订阅对象字段

`id/user_id/target_type/topic_id/entity_id/source_id/keyword_query/target_name/min_score/channel/frequency/active/created_at`

## 匹配与投递

- 文章 `final_score ≥ min_score`；频率闸门：realtime 每轮、daily 24h、weekly 7d；`(subscription_id, article_id)` 去重。
- 通知：`channel/status/error/attempt_count`；站内 `sent`；邮件未配置 SMTP 记 failed 不阻断；Webhook 带 `X-AI-Radar-Signature: sha256=<hmac>`，失败按 `NOTIFICATION_MAX_ATTEMPTS` 重试。
- 定向复核：命中的新通知会触发 `knowledge` 队列任务 `reconcile_targets`（同实体/主题/命中文档幂等入库 + 范围内过期检查 + 实体归一），结果可在 `agent_runs`（`trigger_type=subscription`）与 `agent_steps(tool_name=reconcile_targets)` 审计。
- `/subscriptions/run` 返回 `{match, deliver}`；`match` 含 `subscriptions/matched/created/skipped_duplicate`，以及 `reconcile: {triggered, article_ids, entity_ids, topic_ids, result?}`（仅 `created > 0` 时触发定向知识复核回调；回调异常记录 `error`，不影响匹配结果）。
- 实测：`matched=2/created=2/sent=2`；新通知触发 `knowledge.reconcile_targets`（`trigger_type=subscription`），重复轮次去重后不重复触发。
