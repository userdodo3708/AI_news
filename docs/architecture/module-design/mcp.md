# 模块设计：MCP Server（只读工具）

> 代码：`backend/app/mcp/server.py`、`backend/scripts/run_mcp_server.py`。依赖 extra：`pip install -e ".[mcp]"`（`mcp>=1.0`，代码使用 mcp 2.x `MCPServer` 风格）。

## 1. 目标

把内部检索/查询能力以 MCP 协议暴露给外部 Agent（如 Claude Desktop），**默认只读**，避免外部调用方绕过 Runtime/Review Layer 直接写库。

## 2. 暴露工具（5 个）

| 工具 | 说明 | 后端实现 |
|---|---|---|
| `search_articles(query, top_k?)` | 混合检索文章片段（关键词 + 向量 RRF，向量不可用降级关键词） | `services/search.py` |
| `get_article(article_id)` | 获取文章摘要、要点、评分、来源等详情 | `db/models.py` |
| `search_knowledge(query, limit?)` | 检索知识条目 | `knowledge_items`（状态/向量/关键词） |
| `get_trend_overview(days?)` | 趋势概览（最新指标日、热门主题/实体、信号） | `trends` 逻辑 |
| `list_sources(enabled?)` | 信源清单与状态 | `sources` |

## 3. 启动方式

```bash
cd backend
python scripts/run_mcp_server.py --selftest                         # 直调 5 个只读工具自检
python scripts/run_mcp_server.py                                    # stdio（客户端拉起）
python scripts/run_mcp_server.py --transport sse
python scripts/run_mcp_server.py --transport streamable-http
```

客户端配置示例（Claude Desktop）见根目录 README 与 [deployment.md](../../development/deployment.md)。

## 4. 约束

- 不提供任何写工具；不得在 MCP 中暴露数据库连接串、密钥或原文快照全文。
- 结果只返回摘要/元数据与原文链接，遵守「对外展示附原文链接、不展示全文」。
- 新增工具需：更新本文件与 `docs/api/overview.md`（如适用）、补 `tests/unit/test_mcp_server.py`、确认只读且不含敏感字段。
- 自检记录：`run_mcp_server.py --selftest` 5/5 OK（2026-12-16）。
