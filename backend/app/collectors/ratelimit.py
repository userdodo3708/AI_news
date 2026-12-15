"""域名级限速器（进程内）：同一域名两次请求之间至少间隔 interval_seconds。"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from urllib.parse import urlsplit


class DomainRateLimiter:
    def __init__(
        self,
        interval_seconds: float = 1.0,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.interval = max(0.0, float(interval_seconds))
        self._clock = clock
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _domain(url: str) -> str:
        return urlsplit(url).netloc.lower() or url

    def wait(self, url: str) -> float:
        """必要时等待，返回实际等待秒数。"""
        domain = self._domain(url)
        with self._lock:
            now = self._clock()
            last = self._last.get(domain)
            delay = 0.0
            if last is not None and self.interval > 0:
                remaining = self.interval - (now - last)
                if remaining > 0:
                    delay = remaining
            if delay > 0:
                self._sleep(delay)
            self._last[domain] = self._clock()
        return delay
