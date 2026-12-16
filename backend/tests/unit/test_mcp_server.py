"""MCP Server 工具自检（未安装 mcp 时跳过，CI 默认不装 mcp extra）。"""

import asyncio

import pytest

pytest.importorskip("mcp")


def test_build_server_registers_five_readonly_tools():
    from app.mcp.server import build_server

    server = build_server()
    assert server.name == "ai-radar"
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert {"search_articles", "get_article", "search_knowledge", "get_trend_overview", "list_sources"} <= names
