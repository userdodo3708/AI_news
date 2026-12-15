"""Embedding 客户端（Q3：bge-m3，1024 维）。

支持两种协议：
- openai_compatible / openai / ollama：POST {EMBEDDING_BASE_URL}/embeddings  {"model", "input": [...]}
- tei：POST {EMBEDDING_BASE_URL}/embed  {"inputs": [...]}
返回向量维度必须等于 settings.embedding_dim（默认 1024），否则抛 EmbeddingError。
批次请求失败（如服务端不支持数组输入）时自动降级为逐条请求。
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import httpx

from app.core.config import Settings, get_settings
from app.core.http import make_http_client

logger = logging.getLogger(__name__)


class EmbeddingError(RuntimeError):
    pass


class EmbeddingClient:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        http_client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = http_client
        self._owns_client = http_client is None
        self._sleep = sleep

    def close(self) -> None:
        if self._client is not None and self._owns_client:
            self._client.close()
            self._client = None

    def _client_or_create(self) -> httpx.Client:
        if self._client is None:
            self._client = make_http_client(self.settings.embedding_base_url, timeout=120.0)
        return self._client

    # ------------------------------------------------------------------ public
    def embed_texts(self, texts: list[str], *, batch_size: int = 8) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), max(1, batch_size)):
            batch = texts[start : start + max(1, batch_size)]
            try:
                vectors.extend(self._request(batch))
            except EmbeddingError:
                if len(batch) == 1:
                    raise
                logger.info("Embedding 批量请求失败，降级为逐条请求（batch=%d）", len(batch))
                for text in batch:
                    vectors.extend(self._request([text]))
        for vec in vectors:
            if len(vec) != self.settings.embedding_dim:
                raise EmbeddingError(
                    f"向量维度不符：期望 {self.settings.embedding_dim}，实际 {len(vec)}（模型 {self.settings.embedding_model}）"
                )
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    # ----------------------------------------------------------------- internal
    def _endpoint(self) -> tuple[str, dict[str, str], str]:
        settings = self.settings
        base = (settings.embedding_base_url or "").rstrip("/")
        if not base:
            raise EmbeddingError("EMBEDDING_BASE_URL 未配置")
        provider = settings.embedding_provider.strip().lower()
        headers: dict[str, str] = {}
        if settings.embedding_api_key:
            headers["Authorization"] = f"Bearer {settings.embedding_api_key}"
        if provider == "tei":
            return f"{base}/embed", headers, "tei"
        return f"{base}/embeddings", headers, "openai"

    def _request(self, batch: list[str]) -> list[list[float]]:
        url, headers, kind = self._endpoint()
        if kind == "tei":
            body: dict = {"inputs": batch}
        else:
            body = {"model": self.settings.embedding_model, "input": batch}
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                resp = self._client_or_create().post(url, headers=headers, json=body)
                if resp.status_code == 200:
                    return self._parse(resp.json(), kind)
                last_error = EmbeddingError(f"Embedding HTTP {resp.status_code}: {resp.text[:200]}")
                if resp.status_code == 400:
                    break  # 请求格式问题（如不支持数组输入），交给上层降级为逐条
            except httpx.TransportError as exc:
                last_error = EmbeddingError(f"Embedding 网络错误: {type(exc).__name__}")
            if attempt < 2:
                self._sleep(1.0 * (2**attempt))
        raise last_error or EmbeddingError("Embedding 请求失败")

    @staticmethod
    def _parse(data: object, kind: str) -> list[list[float]]:
        if kind == "tei":
            if isinstance(data, list) and data and isinstance(data[0], list):
                return [[float(x) for x in vec] for vec in data]
            if isinstance(data, list) and data and isinstance(data[0], (int, float)):
                return [[float(x) for x in data]]
            raise EmbeddingError("TEI 响应格式异常")
        if isinstance(data, dict):
            items = data.get("data") or []
            try:
                ordered = sorted(items, key=lambda it: int(it.get("index", 0)))
                return [[float(x) for x in it["embedding"]] for it in ordered]
            except (KeyError, TypeError, ValueError):
                raise EmbeddingError("OpenAI 兼容 Embedding 响应格式异常") from None
        raise EmbeddingError("Embedding 响应格式异常")
