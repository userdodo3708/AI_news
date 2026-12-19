# ADR-010：MCP Server 仅暴露只读工具

- 状态：Accepted
- 日期：2026-12-16
- 关联：三期范围「MCP 扩展」、NFR-COMP-01、FR-API（三期）

## 背景

三期需要把内部能力暴露给外部 Agent（如 Claude Desktop）。若直接开放写能力或数据库访问，外部调用方可绕过 Runtime、权限与 Review Layer 写入不可追溯数据，也会扩大泄露面（快照全文、密钥）。

## 决策

1. 在 `backend/app/mcp/server.py` 提供 MCP Server，仅暴露 5 个**只读**工具：
   `search_articles`、`get_article`、`search_knowledge`、`get_trend_overview`、`list_sources`。
2. 支持 stdio / SSE / streamable-http 传输（`scripts/run_mcp_server.py`），提供 `--selftest` 直调自检。
3. 返回内容限于摘要、要点、评分、知识条目、趋势概览与原文链接；不返回快照全文、不返回任何密钥/连接串。
4. 写操作仍只能通过受 RBAC 保护的 HTTP API / 任务编排 / 定时任务执行。
5. 新增工具必须保持只读，更新文档与 `tests/unit/test_mcp_server.py`。

## 取舍

- 只读限制使外部 Agent 不能通过 MCP 触发采集/分析；如需触发，应通过受控 API 并经过评审后再立项。

## 验证

`scripts/run_mcp_server.py --selftest` 5/5 OK；`tests/unit/test_mcp_server.py`。
