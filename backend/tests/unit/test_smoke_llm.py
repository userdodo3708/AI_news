"""校验 LLM / Embedding 冒烟测试脚本的请求构造、响应解析与维度检查（使用 MockTransport，无网络调用）。"""

import sys
from pathlib import Path

import httpx

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from smoke_llm import check_embedding, check_llm_tier  # noqa: E402

from app.core.config import LLMConfig, Settings  # noqa: E402


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_unconfigured_tier_is_skipped():
    res = check_llm_tier(_client(lambda r: httpx.Response(500)), "small", LLMConfig())
    assert res["status"] == "skipped"
    assert "未配置" in res["detail"]


def test_openai_compatible_chat_ok():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "pong"}}], "usage": {"total_tokens": 12}},
        )

    cfg = LLMConfig(provider="openai", model="test-model", api_key="sk-test", base_url="https://api.example.com/v1")
    res = check_llm_tier(_client(handler), "strong", cfg)
    assert res["status"] == "ok" and "pong" in res["detail"]
    assert seen[0].url.path == "/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer sk-test"
    assert res["usage"]["total_tokens"] == 12


def test_deepseek_uses_default_base():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "pong"}}]})

    cfg = LLMConfig(provider="deepseek", model="deepseek-chat", api_key="sk-x")
    res = check_llm_tier(_client(handler), "medium", cfg)
    assert res["status"] == "ok"
    assert seen[0].url.host == "api.deepseek.com"


def test_anthropic_messages_protocol():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "pong"}], "usage": {"input_tokens": 5}})

    cfg = LLMConfig(provider="anthropic", model="claude-test", api_key="sk-ant-test")
    res = check_llm_tier(_client(handler), "strong", cfg)
    assert res["status"] == "ok"
    req = seen[0]
    assert req.url.host == "api.anthropic.com" and req.url.path == "/v1/messages"
    assert req.headers["x-api-key"] == "sk-ant-test"
    assert req.headers["anthropic-version"] == "2023-06-01"


def test_http_error_is_fail_and_key_is_masked():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid key sk-secret-123")

    cfg = LLMConfig(provider="openai", model="m", api_key="sk-secret-123")
    res = check_llm_tier(_client(handler), "small", cfg)
    assert res["status"] == "fail"
    assert "sk-secret-123" not in res["detail"]


def test_embedding_tei_dim_check():
    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/embed"
        return httpx.Response(200, json=[[0.1] * 1024])

    settings = Settings(
        _env_file=None,
        embedding_provider="tei",
        embedding_base_url="http://embedding:8080",
        embedding_dim=1024,
    )
    assert check_embedding(_client(ok_handler), settings)["status"] == "ok"

    def bad_dim_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[[0.1] * 768])

    res = check_embedding(_client(bad_dim_handler), settings)
    assert res["status"] == "fail" and "维度不符" in res["detail"]


def test_embedding_openai_compatible_and_unconfigured():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/embeddings"
        return httpx.Response(200, json={"data": [{"embedding": [0.2] * 1024}]})

    settings = Settings(
        _env_file=None,
        embedding_provider="openai_compatible",
        embedding_model="bge-m3",
        embedding_base_url="https://embed.example.com/v1",
        embedding_api_key="ek",
    )
    assert check_embedding(_client(handler), settings)["status"] == "ok"

    unconfigured = Settings(_env_file=None, embedding_base_url=None)
    res = check_embedding(_client(lambda r: httpx.Response(500)), unconfigured)
    assert res["status"] == "skipped"
