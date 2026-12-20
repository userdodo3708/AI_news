# 012 外部信号扩展：Hugging Face 与 Reddit（TD-D22）

- 状态：✅ 已完成（2026-12-20）
- 日期：2026-12-20
- 关联：阶段 4 任务 #10（P2）、TD-D22、FR-TRD-02

## 背景与目标

外部信号原仅支持 GitHub stars/forks 与 HN points/comments，热度公式 c/d 项覆盖不足。本次扩展 Hugging Face 模型 likes/downloads 与 Reddit 帖子 score/comments 采集，并纳入讨论量口径。

## 范围

- `app/collectors/external.py`：URL 识别（HF 模型页、Reddit 帖子页）、采集与 24h 去重、失败逐条记录。
- `app/agents/trend.py`：`_discussion` 计入 `reddit_score`、`reddit_comments`、`hf_likes`。
- 数据库：`external_signals.signal_type` 约束补充 `reddit_comments`（`schema.sql`、ORM、Alembic `0004_reddit_comments`）。
- 测试：URL 解析单测、HF/Reddit 采集集成测试。
