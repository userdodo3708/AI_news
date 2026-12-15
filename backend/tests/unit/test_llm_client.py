"""LLMClient 协议转换测试（httpx.MockTransport，无网络）。"""

import json

import httpx
import pytest

from app.core.config import Settings
from app.core.llm import LLMClient, LLMError, extract_json


def _client(handler) -> LLMClient:
    settings = Settings(
        _env_file=None,
        llm_medium_provider="openai",
        llm_medium_model="fake-model",
        llm_medium_api_key="sk-test",
        llm_medium_base_url="https://api.example.com/v1",
        llm_strong_provider="anthropic",
        llm_strong_model="claude-test",
        llm_strong_api_key="sk-ant-test",
    )
    return LLMClient(settings=settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_openai_tool_call_parsing_and_json_mode():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "model": "fake-model",
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {"id": "call_9", "type": "function", "function": {"name": "get_sources", "arguments": '{"tier": 1}'}}
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 21, "completion_tokens": 7},
            },
        )

    llm = _client(handler)
    tools = [{"name": "get_sources", "description": "d", "parameters": {"type": "object", "properties": {}}}]
    resp = llm.chat(
        "medium",
        [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hi"},
        ],
        tools=tools,
        json_mode=True,
    )
    body = json.loads(seen[0].content)
    assert body["tools"][0]["type"] == "function" and body["tools"][0]["function"]["name"] == "get_sources"
    assert body["response_format"] == {"type": "json_object"}
    assert resp.tool_calls[0].name == "get_sources" and resp.tool_calls[0].arguments == {"tier": 1}
    assert resp.tokens_in == 21 and resp.tokens_out == 7


def test_openai_tool_result_message_conversion():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {}})

    llm = _client(handler)
    llm.chat(
        "medium",
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "get_sources", "arguments": {"tier": 1}}]},
            {"role": "tool", "tool_call_id": "c1", "name": "get_sources", "content": "[]"},
        ],
    )
    sent = json.loads(seen[0].content)["messages"]
    assert sent[1]["tool_calls"][0]["function"]["arguments"] == '{"tier": 1}'
    assert sent[2] == {"role": "tool", "tool_call_id": "c1", "content": "[]"}


def test_anthropic_protocol_system_and_tool_use():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "model": "claude-test",
                "content": [
                    {"type": "text", "text": "thinking"},
                    {"type": "tool_use", "id": "tu_1", "name": "get_recent_stats", "input": {"days": 3}},
                ],
                "usage": {"input_tokens": 30, "output_tokens": 9},
            },
        )

    llm = _client(handler)
    tools = [{"name": "get_recent_stats", "description": "d", "parameters": {"type": "object", "properties": {}}}]
    resp = llm.chat("strong", [{"role": "system", "content": "sys prompt"}, {"role": "user", "content": "hi"}], tools=tools)
    req = seen[0]
    body = json.loads(req.content)
    assert req.url.path == "/v1/messages" and req.headers["x-api-key"] == "sk-ant-test"
    assert body["system"] == "sys prompt"
    assert body["tools"][0]["input_schema"] == {"type": "object", "properties": {}}
    assert resp.tool_calls[0].id == "tu_1" and resp.tool_calls[0].arguments == {"days": 3}
    assert resp.tokens_in == 30 and resp.tokens_out == 9


def test_anthropic_tool_result_conversion():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "done"}], "usage": {}})

    llm = _client(handler)
    llm.chat(
        "strong",
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "tu_1", "name": "get_sources", "arguments": {}}]},
            {"role": "tool", "tool_call_id": "tu_1", "name": "get_sources", "content": "[]"},
        ],
    )
    msgs = json.loads(seen[0].content)["messages"]
    assert msgs[1]["content"][0]["type"] == "tool_use"
    assert msgs[2]["role"] == "user" and msgs[2]["content"][0]["type"] == "tool_result"


def test_http_error_retryable_flag_and_unconfigured():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server error")

    llm = _client(handler)
    with pytest.raises(LLMError) as exc_info:
        llm.chat("medium", [{"role": "user", "content": "hi"}])
    assert exc_info.value.retryable is True and exc_info.value.status_code == 500
    assert llm.available("small") is False  # small 未配置


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('前缀说明 {"b": [1, 2]} 后缀') == {"b": [1, 2]}
    with pytest.raises(LLMError):
        extract_json("not json at all")
