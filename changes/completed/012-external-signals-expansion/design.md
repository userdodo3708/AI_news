# 012 Design

- URL 识别：`huggingface_repo_from_url` 匹配 `huggingface.co/{owner}/{repo}`（跳过 papers/blog/datasets/spaces 等保留路径）；`reddit_post_from_url` 匹配 `/r/{sub}/comments/{id}`。
- 采集：HF `GET https://huggingface.co/api/models/{repo}` → `likes`、`downloads` 写 `hf_likes`、`hf_downloads`；Reddit `GET https://www.reddit.com/r/{sub}/comments/{id}.json?limit=1` → `score`、`num_comments` 写 `reddit_score`、`reddit_comments`。
- 幂等/限流：沿用 24h 内同 `(article_id, signal_type)` 跳过；失败写入 `failures` 不阻塞其他条目。
- 热度口径：`_discussion` 聚合 HN + Reddit + HF likes；`github_stars` 仍用于 7 日 star 增量；不写入任何推测值。
- 迁移：`0004_reddit_comments` 重建 `external_signals_signal_type_check`（包含 `reddit_comments`）；downgrade 先删除该类信号再恢复旧约束。
