"""告警发送（Q10：Webhook；失败不抛出，避免影响主流程）。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


def send_alert(settings: Settings, event: str, payload: dict[str, Any], *, client: httpx.Client | None = None) -> bool:
    url = settings.alert_webhook_url
    if not url:
        logger.warning("告警未发送（未配置 ALERT_WEBHOOK_URL）: event=%s payload=%s", event, payload)
        return False
    body = {"event": event, "timestamp": datetime.now(UTC).isoformat(), **payload}
    try:
        if client is not None:
            resp = client.post(url, json=body)
        else:
            resp = httpx.post(url, json=body, timeout=5.0)
        return 200 <= resp.status_code < 300
    except Exception as exc:  # noqa: BLE001
        logger.warning("告警发送失败: %s", exc)
        return False
