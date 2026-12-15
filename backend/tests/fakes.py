"""测试替身：脚本化的 FakeLLM（不使用网络与真实模型）。"""

from __future__ import annotations

from typing import Any

from app.core.llm import LLMError, LLMResponse, ToolCall  # noqa: F401  (供测试导入)


class FakeLLM:
    def __init__(self, responses: list[Any] | None = None, *, available: bool = True, errors: list[Any] | None = None):
        self.responses = list(responses or [])
        self.errors = list(errors or [])
        self._available = available
        self.calls: list[dict[str, Any]] = []

    def available(self, tier: str) -> bool:
        return self._available

    def chat(
        self,
        tier: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.calls.append(
            {
                "tier": tier,
                "messages": [dict(m) for m in messages],
                "tools": tools,
                "max_tokens": max_tokens,
                "json_mode": json_mode,
            }
        )
        if self.errors:
            err = self.errors.pop(0)
            if err is not None:
                raise err
        if not self.responses:
            raise AssertionError("FakeLLM 没有更多预设响应")
        item = self.responses.pop(0)
        if callable(item):
            return item(tier, messages, tools)
        return item


def text_response(text: str, *, tokens_in: int = 10, tokens_out: int = 5) -> LLMResponse:
    return LLMResponse(text=text, tokens_in=tokens_in, tokens_out=tokens_out, model="fake", provider="fake")


def tool_response(
    name: str, arguments: dict[str, Any], *, call_id: str = "call_1", tokens_in: int = 10, tokens_out: int = 5
) -> LLMResponse:
    return LLMResponse(
        text="",
        tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)],
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        model="fake",
        provider="fake",
    )
