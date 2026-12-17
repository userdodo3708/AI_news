"""Playwright 渲染适配器（TD-D07）：可选依赖，浏览器缺失时降级为 HTTP 抓取。

- `render_html(url)`：用 Chromium 打开页面并返回渲染后的 HTML；
  未安装 `playwright`（collector extra）或浏览器二进制缺失时抛 `RenderUnavailable`。
- 调用方（`adapters.fetch_html` / `fetch_playwright`）负责捕获并降级，不中断采集。
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_MS = 20_000


class RenderUnavailable(RuntimeError):
    """Playwright 不可用（未安装依赖、未安装浏览器或渲染失败）。"""


def available() -> bool:
    """是否安装了 playwright Python 包（不代表浏览器已安装）。"""
    try:
        import playwright.sync_api  # noqa: F401

        return True
    except Exception:  # noqa: BLE001
        return False


def render_html(
    url: str,
    *,
    wait_selector: str | None = None,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    user_agent: str | None = None,
    wait_after_ms: int = 1200,
) -> str:
    """渲染页面并返回 HTML；失败统一抛 `RenderUnavailable`。"""
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RenderUnavailable("未安装 playwright（pip install -e '.[collector]'）") from exc

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                page: Any = browser.new_page(user_agent=user_agent) if user_agent else browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                if wait_selector:
                    try:
                        page.wait_for_selector(wait_selector, timeout=timeout_ms)
                    except PlaywrightTimeoutError:
                        logger.info("Playwright 等待选择器超时: %s %s", url, wait_selector)
                elif wait_after_ms:
                    page.wait_for_timeout(wait_after_ms)
                return page.content()
            finally:
                browser.close()
    except RenderUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001  浏览器缺失、导航失败、超时等统一降级
        raise RenderUnavailable(f"Playwright 渲染失败: {type(exc).__name__}: {exc}") from exc
