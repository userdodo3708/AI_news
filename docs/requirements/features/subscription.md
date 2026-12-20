# 功能需求：持续追踪（Subscription & Tracking）

## 需求条目

| ID | 需求 | 状态 | 实现 |
|---|---|---|---|
| FR-SUB-01 | 用户可订阅主题、实体、关键词或信源 | ✅ | `app/services/subscriptions.py`、`/api/v1/subscriptions`（GET/POST/PATCH/DELETE/run）、前端 `/subscriptions` |
| FR-SUB-02 | 有新进展且分数达标时按频率推送（站内、邮件、Webhook） | ✅ | Beat `match-subscriptions`(600s) / `deliver-notifications`(120s)；`notifications` 渠道 in_app/email/webhook，HMAC 签名与重试 |
| FR-SUB-03 | 订阅对象出现重大变化时自动更新相关知识条目 | ✅ | Knowledge Agent 常规轮次四状态流转；订阅新通知触发 `knowledge.reconcile_targets` 定向复核（TD-D24 关闭 2026-12-20）：目标文档幂等入库、范围内过期检查、实体归一、`reconcile_targets` 审计 |

## 匹配规则

- 目标类型：`topic` / `entity` / `source` / `keyword`（`keyword_query`）。
- 阈值：文章 `final_score ≥ min_score`（缺省 60；显式传 `0` 不被默认值覆盖）。
- 频率闸门：`realtime` 每轮参与；`daily` 24 小时内不重复；`weekly` 7 天内不重复。
- 去重：同一 `(subscription_id, article_id)` 只生成一次通知。
- 归属：订阅/通知按登录用户隔离，非 admin 仅见本人；admin 可管理全部。
- 投递：站内直发 `sent`；SMTP 未配置记 `failed` 不阻断站内；Webhook 头 `X-AI-Radar-Signature: sha256=<hmac>`，失败按 `NOTIFICATION_MAX_ATTEMPTS=3` 重试。

## 验收与测试

- 单元：`test_subscriptions_utils.py`。
- 集成：`tests/integration/test_phase3_db.py`（第二轮匹配 `skipped_duplicate ≥ 1`、Webhook 500 重试计数）。
- 实测：新建 keyword 订阅后 `/subscriptions/run` 返回 `matched=2/created=2/sent=2`。
