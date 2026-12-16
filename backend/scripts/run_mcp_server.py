"""MCP Server 入口：默认 stdio（供 Claude Desktop 等客户端拉起）。

用法：
    python scripts/run_mcp_server.py            # stdio
    python scripts/run_mcp_server.py --selftest # 直接调用各工具做自检（不启动协议）

客户端配置示例（Claude Desktop / 其他 MCP 客户端）：
    {
      "mcpServers": {
        "ai-radar": {
          "command": "D:/path/to/backend/.venv/Scripts/python.exe",
          "args": ["scripts/run_mcp_server.py"],
          "cwd": "D:/path/to/backend",
          "env": {"DATABASE_URL": "postgresql+psycopg://airadar@localhost:5432/airadar"}
        }
      }
    }
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _selftest() -> int:
    from app.mcp.server import (
        get_article,
        get_trend_overview,
        list_sources,
        search_articles,
        search_knowledge,
    )

    checks = {
        "search_articles": search_articles("agent memory", 3),
        "get_article": get_article(28),
        "search_knowledge": search_knowledge("", 3),
        "get_trend_overview": get_trend_overview(7, 3),
        "list_sources": list_sources(),
    }
    for name, result in checks.items():
        preview = json.dumps(result, ensure_ascii=False)
        print(f"[OK] {name}: {preview[:180]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Radar MCP Server")
    parser.add_argument("--selftest", action="store_true", help="直接调用工具函数自检，不启动 MCP 协议")
    parser.add_argument(
        "--transport",
        default="stdio",
        choices=("stdio", "sse", "streamable-http"),
        help="传输方式（默认 stdio）",
    )
    args = parser.parse_args()
    if args.selftest:
        return _selftest()

    from app.mcp.server import build_server

    build_server().run(args.transport)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
