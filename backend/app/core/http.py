"""HTTP 客户端构造：对本地服务绕过系统代理配置。

本机开发常开启 HTTP 代理（如 127.0.0.1:12450），Windows 的代理设置会被 httpx 的
trust_env 读取，访问 localhost / host.docker.internal 时也被转发到代理而返回 502。
这里对明确的本地地址关闭 trust_env，其余地址保持系统代理行为。
"""

from __future__ import annotations

import httpx

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}


def is_local_endpoint(url: str | None) -> bool:
    if not url:
        return False
    host = (httpx.URL(url).host or "").lower()
    return host in LOCAL_HOSTS or host.startswith("127.")


def make_http_client(url: str | None, *, timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, trust_env=not is_local_endpoint(url))
