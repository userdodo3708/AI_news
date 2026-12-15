"""pytest 全局配置：标记为 db 的集成测试默认跳过（CI 无数据库），本地可设 RUN_DB_TESTS=1 运行。"""

from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("RUN_DB_TESTS") == "1":
        return
    skip_db = pytest.mark.skip(reason="需要真实 PostgreSQL：设置 RUN_DB_TESTS=1 并指向本地库后运行")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip_db)
