# API：元信息与系统健康检查

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/meta/scoring` | 公开读 | 评分版本、权重、阈值 |
| GET | `/api/v1/meta/heat` | 公开读 | 热度公式版本与系数 a/b/c/d |
| GET | `/api/v1/meta/pricing` | 公开读 | 模型单价表与 `pricing_v2` 版本 |
| GET | `/healthz` | 公开 | 存活探针：`{status, version}` |
| GET | `/readyz` | 公开 | 就绪探针：数据库、Redis、LLM 配置、Embedding、安全配置计数 |

## `/api/v1/meta/scoring`

```json
{
  "version": "scoring_v1",
  "weights": {"importance": 0.45, "novelty": 0.30, "credibility": 0.25},
  "thresholds": {"reject": 40.0, "standard": 60.0, "featured": 75.0, "default_subscription_min_score": 60.0}
}
```

## `/api/v1/meta/heat`

```json
{"version": "heat_v1", "a": 12.0, "b": 15.0, "c": 4.0, "d": 2.0}
```

## `/api/v1/meta/pricing`

返回三档模型输入/输出单价（USD / 1K tokens）与版本 `pricing_v2`；当前按 DeepSeek `deepseek-flash` 峰值价、缓存未命中保守估算（输入 0.0003、输出 0.0012）。

## `/readyz`

- 200：数据库可用（`database.ok=true`）；503：数据库不可用。
- 返回 `checks.database`、`checks.redis`、`checks.llm_configured`（small/medium/strong configured 布尔）、`checks.embedding`（model、dim）、`checks.security`（errors、warnings、codes）。
- Redis 或 LLM 未配置不阻塞 API 就绪，仅反映在 checks 中。
