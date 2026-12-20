# 013 外部信号扩展：Hugging Face 与 Reddit（TD-D22）

- 关联：`/changes/completed/012-external-signals-expansion/`；阶段 4 任务 #10（P2）；FR-TRD-02、TD-D22
- 时间：2026-12-20

## 背景与目标

外部信号原仅 GitHub stars/forks 与 HN points/comments。扩展 HF 模型页 likes/downloads 与 Reddit 帖子 score/comments，丰富热度公式 d 项（讨论量）来源。

## 技术方案

1. `app/collectors/external.py`：
   - `huggingface_repo_from_url`：匹配 `huggingface.co/{owner}/{repo}`，跳过 papers/blog/datasets/spaces 等保留路径；
   - `reddit_post_from_url`：匹配 `/r/{sub}/comments/{id}`；
   - 采集：HF `GET https://huggingface.co/api/models/{repo}` 写 `hf_likes`、`hf_downloads`；Reddit `GET https://www.reddit.com/r/{sub}/comments/{id}.json?limit=1` 写 `reddit_score`、`reddit_comments`；
   - 同一 `(article_id, signal_type)` 24h 内跳过；失败逐条记录 `failures`（`signal=huggingface|reddit`）；返回新增 `hf_captured`、`reddit_captured`。
2. `app/agents/trend.py::_discussion`：讨论量纳入 `hn_points`、`hn_comments`、`reddit_score`、`reddit_comments`、`hf_likes`。
3. Schema/迁移：`external_signals` 的 `signal_type` CHECK 原包含 `reddit_score/hf_likes/hf_downloads` 但缺 `reddit_comments`；更新 `schema.sql` 与 ORM，并新增 Alembic `0004_reddit_comments`（重建约束；downgrade 删除 `reddit_comments` 行后恢复旧约束）。

## 影响分析

- 数据库：迁移 `0004_reddit_comments`；本地库已 `alembic upgrade head`。
- 采集：仅对 URL 可识别的已分析文章采集；Reddit 公共 JSON 可能限流，失败按条目记录不阻塞。
- 热度：`heat_v1` 公式与版本不变，仅扩展讨论量输入信号类型；无历史指标改写（需重算时按既有 Beat 回溯 14 天流程）。

## 验证证据

- 单元：`test_external_signals.py` 新增 HF/Reddit URL 解析用例。
- 集成：`test_phase2_db.py::test_capture_external_signals_huggingface_and_reddit` 通过（MockTransport 返回 HF/Reddit JSON；断言类型与值；第二轮 `skipped_recent`）。
- 迁移 `0004_reddit_comments` 在本机 PostgreSQL 应用成功。
- 全量：**350 passed**（322 单元 + 28 DB 集成），ruff 通过。

## 遗留

- `arxiv_citations` 等其余信号类型采集未实现；Reddit API 条款/限流需上线前复核。
