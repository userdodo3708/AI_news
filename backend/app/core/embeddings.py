"""Embedding 客户端（Q3：bge-m3，1024 维）。

支持三种协议：
- openai_compatible / openai / ollama：POST {EMBEDDING_BASE_URL}/embeddings  {"model", "input": [...]}
- tei：POST {EMBEDDING_BASE_URL}/embed  {"inputs": [...]}
- local_onnx：直接读取本地模型目录（onnx/model.onnx + tokenizer.json），CPU 推理
返回向量维度必须等于 settings.embedding_dim（默认 1024），否则抛 EmbeddingError。
批次请求失败（如服务端不支持数组输入）时自动降级为逐条请求。
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from app.core.config import Settings, get_settings
from app.core.http import make_http_client

logger = logging.getLogger(__name__)

LOCAL_PROVIDERS = {"local", "local_onnx", "onnx", "sentence_transformers"}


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
        self._session: object | None = None
        self._tokenizer: object | None = None
        self._local_lock = threading.Lock()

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
    def _is_local(self) -> bool:
        return self.settings.embedding_provider.strip().lower() in LOCAL_PROVIDERS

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
        if self._is_local():
            return self._embed_local(batch)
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

    def _load_local(self) -> tuple[object, object]:
        if self._session is not None and self._tokenizer is not None:
            return self._session, self._tokenizer
        with self._local_lock:
            if self._session is not None and self._tokenizer is not None:
                return self._session, self._tokenizer
            path_value = (self.settings.embedding_model_path or "").strip()
            if not path_value:
                raise EmbeddingError("EMBEDDING_MODEL_PATH 未配置（local_onnx 需要本地模型目录）")
            root = Path(path_value)
            if root.is_file() and root.suffix.lower() == ".onnx":
                model_file, tokenizer_file = root, root.parent / "tokenizer.json"
            else:
                model_file = root / "onnx" / "model.onnx"
                if not model_file.exists():
                    model_file = root / "model.onnx"
                tokenizer_file = root / "tokenizer.json"
                if not tokenizer_file.exists():
                    tokenizer_file = root / "onnx" / "tokenizer.json"
            if not model_file.exists():
                raise EmbeddingError(f"未找到 ONNX 模型文件: {model_file}")
            if not tokenizer_file.exists():
                raise EmbeddingError(f"未找到 tokenizer.json: {tokenizer_file}")
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer
            except ImportError as exc:  # pragma: no cover - 依赖缺失时的提示
                raise EmbeddingError(
                    "local_onnx 需要安装 onnxruntime 与 tokenizers（uv pip install onnxruntime tokenizers）"
                ) from exc
            options = ort.SessionOptions()
            if self.settings.embedding_onnx_threads > 0:
                options.intra_op_num_threads = self.settings.embedding_onnx_threads
            logger.info("加载本地 Embedding 模型: %s", model_file)
            session = ort.InferenceSession(
                str(model_file), sess_options=options, providers=["CPUExecutionProvider"]
            )
            tokenizer = Tokenizer.from_file(str(tokenizer_file))
            tokenizer.enable_truncation(max_length=max(16, int(self.settings.embedding_max_length)))
            tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
            self._session, self._tokenizer = session, tokenizer
            return session, tokenizer

    def _embed_local(self, batch: list[str]) -> list[list[float]]:
        import numpy as np

        session, tokenizer = self._load_local()
        try:
            encodings = tokenizer.encode_batch(batch)  # type: ignore[attr-defined]
            input_ids = np.array([e.ids for e in encodings], dtype=np.int64)
            attention_mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
            feeds: dict[str, object] = {"input_ids": input_ids, "attention_mask": attention_mask}
            input_names = {item.name for item in session.get_inputs()}  # type: ignore[attr-defined]
            if "token_type_ids" in input_names:
                feeds["token_type_ids"] = np.zeros_like(input_ids)
            outputs = session.run(None, feeds)  # type: ignore[attr-defined]
            output_names = [item.name for item in session.get_outputs()]  # type: ignore[attr-defined]
            if "sentence_embedding" in output_names:
                vectors = outputs[output_names.index("sentence_embedding")]
            else:
                hidden = outputs[0]
                vectors = hidden[:, 0, :]  # bge-m3 使用 CLS pooling
            vectors = np.asarray(vectors, dtype=np.float32)
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            vectors = vectors / norms
            return [[float(x) for x in row] for row in vectors]
        except EmbeddingError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingError(f"本地 Embedding 推理失败: {type(exc).__name__}: {exc}") from exc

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
