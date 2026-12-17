"""LLM 客户端：按档位（small / medium / strong）路由，支持 OpenAI 兼容协议与 Anthropic Messages 协议。

- 统一的内部消息格式（neutral messages）：
    {"role": "system", "content": str}
    {"role": "user", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "arguments": dict}]}
    {"role": "tool", "tool_call_id": str, "name": str, "content": str}
- 支持工具调用（OpenAI function calling / Anthropic tool_use）与 JSON 输出解析
- 密钥只从配置读取，不写日志
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import LLMConfig, LLMTier, Settings, get_settings
from app.core.observability import current_scope, get_tracer, summarize_messages
from app.services.pricing import cost_details, estimate_cost

ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_OPENAI_COMPAT_BASES = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "ollama": "http://localhost:11434/v1",
}
# 推理型模型把 max_tokens 全用于 reasoning 时，content 为空：自动扩预算重试一次（上限防成本失控）
REASONING_RETRY_MIN_TOKENS = 1024
REASONING_RETRY_MAX_TOKENS = 8192


class LLMError(RuntimeError):
    """LLM 调用失败（网络、HTTP 错误、响应不可解析）。"""

    def __init__(self, message: str, *, retryable: bool = False, status_code: int | None = None) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    provider: str = ""
    latency_ms: int = 0
    cost_usd: float = 0.0


def extract_json(text: str) -> dict[str, Any]:
    """从模型文本中提取 JSON 对象（容忍 ```json 代码块与前后说明文字）。失败抛出 LLMError。"""
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", stripped, re.S)
    if fence:
        stripped = fence.group(1).strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        start, end = stripped.find("{"), stripped.rfind("}")
        if start == -1 or end <= start:
            raise LLMError("模型输出中没有 JSON 对象") from None
        try:
            data = json.loads(stripped[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"模型输出 JSON 解析失败: {exc}") from None
    if not isinstance(data, dict):
        raise LLMError("模型输出的 JSON 顶层必须是对象")
    return data


class LLMClient:
    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = http_client
        self._owns_client = http_client is None

    def close(self) -> None:
        if self._client is not None and self._owns_client:
            self._client.close()
            self._client = None

    def available(self, tier: LLMTier) -> bool:
        return self.settings.llm(tier).configured

    def _client_or_create(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=60.0)
        return self._client

    # ------------------------------------------------------------------ public
    def chat(
        self,
        tier: LLMTier,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        """LLM 调用入口；处于 Langfuse 轨迹作用域时自动上报 generation（T-04）。"""
        cfg = self.settings.llm(tier)
        scope = current_scope()
        tracer = get_tracer(self.settings)
        obs = None
        if scope and scope.trace_id and tracer.enabled and not scope.suppress_llm_generation:
            name = f"{scope.agent or 'llm'}.{scope.stage or 'chat'}"
            meta = {
                "run_id": scope.run_id,
                "agent_name": scope.agent,
                "prompt_version": scope.prompt_version,
                "tier": tier,
                "provider": cfg.provider,
                "model": cfg.model,
                "json_mode": json_mode,
                "tool_names": [t.get("name") for t in tools] if tools else None,
                **(scope.metadata or {}),
            }
            obs = tracer.generation(
                scope.trace_id,
                name,
                model=cfg.model,
                input={"messages": summarize_messages(messages), "max_tokens": max_tokens, "temperature": temperature},
                metadata=meta,
                version=scope.prompt_version,
            )
        try:
            resp = self._chat_impl(tier, messages, tools=tools, max_tokens=max_tokens, temperature=temperature, json_mode=json_mode)
        except LLMError as exc:
            if obs is not None:
                obs.update(
                    level="ERROR",
                    status_message=str(exc)[:400],
                    metadata={
                        "run_id": scope.run_id if scope else None, "tier": tier, "provider": cfg.provider,
                        "model": cfg.model, "http_status": exc.status_code, "retryable": exc.retryable,
                    },
                ).end()
            raise
        resp.cost_usd = estimate_cost(self.settings, tier, resp.tokens_in, resp.tokens_out)
        if obs is not None:
            output: Any = (
                resp.text[:1500]
                if resp.text
                else {"tool_calls": [{"name": tc.name, "arguments": tc.arguments} for tc in resp.tool_calls]}
            )
            details = cost_details(self.settings, tier, resp.tokens_in, resp.tokens_out)
            update_kwargs: dict[str, Any] = {
                "output": output,
                "model": resp.model or cfg.model,
                "usage_details": {"input": resp.tokens_in, "output": resp.tokens_out, "total": resp.tokens_in + resp.tokens_out},
                "metadata": {
                    "run_id": scope.run_id if scope else None,
                    "provider": resp.provider or cfg.provider,
                    "model": resp.model or cfg.model,
                    "tier": tier,
                    "latency_ms": resp.latency_ms,
                    "tokens_in": resp.tokens_in,
                    "tokens_out": resp.tokens_out,
                    "cost_usd": resp.cost_usd,
                    "pricing_version": self.settings.pricing_version,
                },
            }
            if details:
                update_kwargs["cost_details"] = details
            obs.update(**update_kwargs)
            obs.end()
        return resp

    def _chat_impl(
        self,
        tier: LLMTier,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        cfg = self.settings.llm(tier)
        if not cfg.configured:
            raise LLMError(f"LLM 档位 {tier!r} 未配置（provider/model 为空）")
        provider = cfg.provider.strip().lower()
        if provider == "anthropic":
            return self._call_anthropic(cfg, messages, tools, max_tokens, temperature)
        return self._call_openai_compat(cfg, messages, tools, max_tokens, temperature, json_mode)

    # ------------------------------------------------------------ OpenAI compat
    def _call_openai_compat(
        self,
        cfg: LLMConfig,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
        json_mode: bool,
    ) -> LLMResponse:
        provider = cfg.provider.strip().lower()
        base = cfg.base_url or DEFAULT_OPENAI_COMPAT_BASES.get(provider, "https://api.openai.com/v1")
        url = f"{base.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {}
        if cfg.api_key:
            headers["Authorization"] = f"Bearer {cfg.api_key}"
        body: dict[str, Any] = {
            "model": cfg.model,
            "messages": [self._to_openai_message(m) for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
            body["tool_choice"] = "auto"
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        started = time.perf_counter()
        resp = self._post(url, headers, body, provider)
        try:
            data = resp.json()
            choice = data["choices"][0]
            msg = choice.get("message") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"OpenAI 兼容响应格式异常: {exc}") from None
        usage = data.get("usage") or {}
        tokens_in = int(usage.get("prompt_tokens") or 0)
        tokens_out = int(usage.get("completion_tokens") or 0)
        text, tool_calls, finish_reason, reasoning_len = self._parse_openai_choice(msg, choice)

        # 推理型模型（如 deepseek-flash）可能把 max_tokens 全部用于 reasoning，导致 content 为空：
        # 放大预算重试一次；仍无最终答案时抛出可定位的错误，避免上游把空串当正常结果。
        retry_tokens = min(max(max_tokens * 4, REASONING_RETRY_MIN_TOKENS), REASONING_RETRY_MAX_TOKENS)
        if not text and not tool_calls and reasoning_len and retry_tokens > max_tokens:
            body["max_tokens"] = retry_tokens
            retry_resp = self._post(url, headers, body, provider)
            try:
                retry_data = retry_resp.json()
                retry_choice = retry_data["choices"][0]
                retry_msg = retry_choice.get("message") or {}
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMError(f"OpenAI 兼容响应格式异常: {exc}") from None
            retry_usage = retry_data.get("usage") or {}
            tokens_in += int(retry_usage.get("prompt_tokens") or 0)
            tokens_out += int(retry_usage.get("completion_tokens") or 0)
            text, tool_calls, finish_reason, reasoning_len = self._parse_openai_choice(retry_msg, retry_choice)
            data = retry_data
        if not text and not tool_calls and reasoning_len:
            raise LLMError(
                f"模型仅返回推理内容（finish_reason={finish_reason or 'unknown'}，reasoning 长度 {reasoning_len}），"
                f"未产生最终答案（max_tokens {max_tokens} → {retry_tokens}）；请改用非推理模型或调大 max_tokens"
            ) from None

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=str(data.get("model") or cfg.model),
            provider=cfg.provider,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    @staticmethod
    def _parse_openai_choice(msg: dict[str, Any], choice: dict[str, Any]) -> tuple[str, list[ToolCall], str, int]:
        """解析 OpenAI 兼容的 message：返回 (文本, 工具调用, finish_reason, 推理内容长度)。"""
        tool_calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except (json.JSONDecodeError, TypeError):
                args = {"_raw": raw_args}
            tool_calls.append(ToolCall(id=str(tc.get("id") or f"call_{len(tool_calls)}"), name=str(fn.get("name") or ""), arguments=args))
        reasoning_len = len(str(msg.get("reasoning_content") or "").strip())
        return str(msg.get("content") or "").strip(), tool_calls, str(choice.get("finish_reason") or ""), reasoning_len

    @staticmethod
    def _to_openai_message(m: dict[str, Any]) -> dict[str, Any]:
        role = m.get("role")
        if role == "assistant" and m.get("tool_calls"):
            return {
                "role": "assistant",
                "content": m.get("content") or None,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc.get("arguments") or {}, ensure_ascii=False)},
                    }
                    for tc in m["tool_calls"]
                ],
            }
        if role == "tool":
            return {"role": "tool", "tool_call_id": m.get("tool_call_id", ""), "content": str(m.get("content") or "")}
        return {"role": role, "content": m.get("content", "")}

    # --------------------------------------------------------------- Anthropic
    def _call_anthropic(
        self,
        cfg: LLMConfig,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        base = (cfg.base_url or "https://api.anthropic.com").rstrip("/")
        url = f"{base}/v1/messages"
        headers = {"x-api-key": cfg.api_key or "", "anthropic-version": ANTHROPIC_VERSION}
        system_parts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
        body: dict[str, Any] = {
            "model": cfg.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": self._to_anthropic_messages([m for m in messages if m.get("role") != "system"]),
        }
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        if tools:
            body["tools"] = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "input_schema": t.get("parameters", {"type": "object", "properties": {}}),
                }
                for t in tools
            ]
        started = time.perf_counter()
        resp = self._post(url, headers, body, cfg.provider)
        try:
            data = resp.json()
            blocks = data.get("content") or []
        except (ValueError, TypeError) as exc:
            raise LLMError(f"Anthropic 响应格式异常: {exc}") from None
        texts: list[str] = []
        tool_calls: list[ToolCall] = []
        for b in blocks:
            if b.get("type") == "text":
                texts.append(str(b.get("text") or ""))
            elif b.get("type") == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=str(b.get("id") or f"call_{len(tool_calls)}"),
                        name=str(b.get("name") or ""),
                        arguments=dict(b.get("input") or {}),
                    )
                )
        usage = data.get("usage") or {}
        return LLMResponse(
            text="\n".join(t for t in texts if t).strip(),
            tool_calls=tool_calls,
            tokens_in=int(usage.get("input_tokens") or 0),
            tokens_out=int(usage.get("output_tokens") or 0),
            model=str(data.get("model") or cfg.model),
            provider=cfg.provider,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    @staticmethod
    def _to_anthropic_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role")
            if role == "assistant":
                content: list[dict[str, Any]] = []
                if m.get("content"):
                    content.append({"type": "text", "text": str(m["content"])})
                for tc in m.get("tool_calls") or []:
                    content.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc.get("arguments") or {}})
                out.append({"role": "assistant", "content": content or [{"type": "text", "text": ""}]})
            elif role == "tool":
                block = {"type": "tool_result", "tool_use_id": m.get("tool_call_id", ""), "content": str(m.get("content") or "")}
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
            else:
                out.append({"role": "user", "content": str(m.get("content") or "")})
        return out

    # ------------------------------------------------------------------ shared
    def _post(self, url: str, headers: dict[str, str], body: dict[str, Any], provider: str) -> httpx.Response:
        client = self._client_or_create()
        try:
            resp = client.post(url, headers=headers, json=body)
        except httpx.TransportError as exc:
            raise LLMError(f"LLM 请求网络错误（{provider}）: {type(exc).__name__}", retryable=True) from None
        if resp.status_code != 200:
            retryable = resp.status_code == 429 or resp.status_code >= 500
            raise LLMError(
                f"LLM 返回 HTTP {resp.status_code}（{provider}）: {resp.text[:200]}",
                retryable=retryable,
                status_code=resp.status_code,
            )
        return resp
