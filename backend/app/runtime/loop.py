"""单节点内的 Agent Loop：推理 → 工具调用 → 观察，带预算、步数、重试与上下文压缩。

状态流转（节点间跳转、并行、检查点、人工中断）由 LangGraph 负责（app/graph）；
本模块只处理单个节点内部的循环，不感知其他节点。
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings
from app.core.llm import LLMClient, LLMError, LLMResponse, extract_json
from app.core.observability import current_scope, get_tracer
from app.runtime.context import AgentContext
from app.runtime.errors import (
    AgentError,
    AgentOutputError,
    BudgetExceeded,
    MaxStepsExceeded,
)
from app.runtime.recorder import record_step, safe_json
from app.runtime.tools import ToolRegistry, ToolSpec

JSON_CORRECTION_PROMPT = "请只输出一个合法的 JSON 对象，不要包含任何解释性文字或 Markdown 代码块。"


@dataclass
class AgentResult:
    output: dict[str, Any]
    steps_used: int = 0
    tokens_used: int = 0
    stopped_reason: str = "completed"


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """粗略估算上下文 token（约 4 字符 / token），用于预算与压缩触发判断。"""
    chars = 0
    for m in messages:
        content = m.get("content")
        chars += len(content) if isinstance(content, str) else len(json.dumps(content, ensure_ascii=False, default=str))
        if m.get("tool_calls"):
            chars += len(json.dumps(m["tool_calls"], ensure_ascii=False, default=str))
        chars += 8
    return max(1, chars // 4)


def _group_units(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """把消息按「assistant(tool_calls) + 其后的 tool 结果」成组，保证压缩后协议仍合法。"""
    units: list[list[dict[str, Any]]] = []
    i = 0
    while i < len(messages):
        m = messages[i]
        if m.get("role") == "assistant" and m.get("tool_calls"):
            group = [m]
            i += 1
            while i < len(messages) and messages[i].get("role") == "tool":
                group.append(messages[i])
                i += 1
            units.append(group)
        else:
            units.append([m])
            i += 1
    return units


def compress_messages(
    messages: list[dict[str, Any]],
    *,
    token_budget: int,
    trigger_ratio: float = 0.7,
    keep_recent_units: int = 3,
    max_chars_per_tool: int = 1200,
) -> tuple[list[dict[str, Any]], bool]:
    """上下文压缩（DEVELOPMENT_PLAN §6.1.1）。

    当估算 token 超过预算的 70% 时：截断过长的工具结果；保留首条用户目标与最近若干组消息，
    更早的「工具调用 + 结果」折叠为一条要点摘要消息，避免破坏 tool_call 协议。
    返回 (新消息列表, 是否发生压缩)。
    """
    if estimate_tokens(messages) <= token_budget * trigger_ratio:
        return messages, False

    system = [dict(m) for m in messages if m.get("role") == "system"]
    rest = [dict(m) for m in messages if m.get("role") != "system"]
    # 先截断过长的工具输出
    for m in rest:
        if m.get("role") == "tool":
            content = str(m.get("content") or "")
            if len(content) > max_chars_per_tool:
                m["content"] = content[:max_chars_per_tool] + "…[已截断]"

    units = _group_units(rest)
    if len(units) <= keep_recent_units:
        return system + [m for u in units for m in u], True

    dropped = units[:-keep_recent_units]
    kept = units[-keep_recent_units:]

    goal_hint = ""
    for m in rest:
        if m.get("role") == "user":
            goal_hint = str(m.get("content") or "")[:500]
            break
    lines: list[str] = []
    for unit in dropped[-20:]:
        for m in unit:
            if m.get("role") == "tool":
                lines.append(f"- {m.get('name', 'tool')}: {str(m.get('content') or '')[:160]}")
    summary_text = (
        f"【上下文压缩】更早的 {len(dropped)} 组消息（工具调用与结果）已折叠。\n"
        f"原始目标：{goal_hint}\n"
        f"关键工具结果摘要：\n{chr(10).join(lines)[:1800] or '（无工具结果）'}"
    )
    compressed = system + [{"role": "user", "content": summary_text}] + [m for u in kept for m in u]
    return compressed, True


class AgentLoop:
    """模型驱动的 Agent Loop（OpenAI 兼容 / Anthropic 工具调用协议通用）。"""

    def __init__(
        self,
        llm: LLMClient,
        tools: ToolRegistry,
        *,
        settings: Settings | None = None,
        sleep: Callable[[float], None] = time.sleep,
        tier: str = "medium",
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.settings = settings
        self._sleep = sleep
        self.tier = tier
        self.max_llm_attempts = (settings.llm_max_retries if settings else 3) or 3
        self.readonly_tool_attempts = 2
        self.context_trigger_ratio = 0.7

    # --------------------------------------------------------------- public
    def run(
        self,
        ctx: AgentContext,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]] | None = None,
        expect_json: bool = True,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AgentResult:
        convo: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}, *(messages or [])]
        tool_schemas = self.tools.openai_schemas(ctx.agent_name) or None
        local_steps = 0
        json_corrections = 0

        while True:
            if ctx.tokens_used >= ctx.token_budget:
                self._record(ctx, status="error", error="token 预算耗尽", output={"stopped_reason": "budget_exhausted"})
                self._trace_event(
                    ctx, "runtime.budget_exhausted",
                    {"tokens_used": ctx.tokens_used, "token_budget": ctx.token_budget, "local_steps": local_steps},
                    level="WARNING",
                )
                raise BudgetExceeded(f"token 预算耗尽（已用 {ctx.tokens_used} / 预算 {ctx.token_budget}）")
            if local_steps >= ctx.max_steps:
                self._record(ctx, status="error", error=f"超过最大步数 {ctx.max_steps}", output={"stopped_reason": "max_steps_exceeded"})
                self._trace_event(
                    ctx, "runtime.max_steps_exceeded", {"max_steps": ctx.max_steps, "local_steps": local_steps}, level="WARNING"
                )
                raise MaxStepsExceeded(f"节点 {ctx.agent_name} 超过最大步数 {ctx.max_steps}")

            convo, compressed = compress_messages(convo, token_budget=ctx.token_budget, trigger_ratio=self.context_trigger_ratio)
            if compressed:
                self._record(ctx, status="skipped", output={"note": "context_compressed", "messages": len(convo)})

            resp = self._chat_with_retry(ctx, convo, tool_schemas, temperature, max_tokens, expect_json)
            local_steps += 1

            if not resp.tool_calls:
                if not expect_json:
                    self._record(
                        ctx,
                        tool_name=None,
                        output={"text": resp.text[:2000]},
                        tokens_in=resp.tokens_in,
                        tokens_out=resp.tokens_out,
                        latency_ms=resp.latency_ms,
                        cost_usd=resp.cost_usd,
                    )
                    return AgentResult({"text": resp.text}, local_steps, ctx.tokens_used)
                try:
                    data = extract_json(resp.text)
                except LLMError as exc:
                    json_corrections += 1
                    self._record(
                        ctx,
                        output={"invalid_output": resp.text[:1000]},
                        tokens_in=resp.tokens_in,
                        tokens_out=resp.tokens_out,
                        latency_ms=resp.latency_ms,
                        status="error",
                        error=str(exc),
                        cost_usd=resp.cost_usd,
                    )
                    if json_corrections > 1:
                        raise AgentOutputError(f"agent {ctx.agent_name} 连续两次输出非法 JSON") from None
                    convo.append({"role": "assistant", "content": resp.text})
                    convo.append({"role": "user", "content": JSON_CORRECTION_PROMPT})
                    continue
                self._record(
                    ctx,
                    output={"output_keys": sorted(data.keys())},
                    tokens_in=resp.tokens_in,
                    tokens_out=resp.tokens_out,
                    latency_ms=resp.latency_ms,
                    cost_usd=resp.cost_usd,
                )
                return AgentResult(data, local_steps, ctx.tokens_used)

            # ---- 工具调用 ----
            convo.append(
                {
                    "role": "assistant",
                    "content": resp.text,
                    "tool_calls": [{"id": tc.id, "name": tc.name, "arguments": tc.arguments} for tc in resp.tool_calls],
                }
            )
            tokens_recorded = False
            for tc in resp.tool_calls:
                tool_started = time.perf_counter()
                # T-03 Agent Loop 单步 span（每次工具调用）
                step_obs = self._start_tool_span(ctx, tc.name, tc.arguments)
                try:
                    spec = self.tools.get(tc.name, ctx.agent_name)
                except AgentError as exc:
                    self._record(
                        ctx,
                        tool_name=tc.name,
                        input=tc.arguments,
                        status="error",
                        error=str(exc),
                        tokens_in=0 if tokens_recorded else resp.tokens_in,
                        tokens_out=0 if tokens_recorded else resp.tokens_out,
                        cost_usd=0.0 if tokens_recorded else resp.cost_usd,
                    )
                    if step_obs is not None:
                        step_obs.update(level="ERROR", status_message=str(exc)[:300], output={"error": str(exc)[:500]}).end()
                    tokens_recorded = True
                    convo.append(
                        {"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": f"ERROR: {exc}"}
                    )
                    continue

                output, status, error = self._execute_tool(ctx, spec, tc.arguments)
                latency_ms = int((time.perf_counter() - tool_started) * 1000)
                self._record(
                    ctx,
                    tool_name=tc.name,
                    input=tc.arguments,
                    output=output,
                    tokens_in=0 if tokens_recorded else resp.tokens_in,
                    tokens_out=0 if tokens_recorded else resp.tokens_out,
                    cost_usd=0.0 if tokens_recorded else resp.cost_usd,
                    latency_ms=latency_ms,
                    status=status,
                    error=error,
                )
                if step_obs is not None:
                    step_obs.update(
                        output={"result": output} if status == "ok" else {"error": error},
                        metadata={
                            "run_id": ctx.run_id,
                            "step_no": ctx.step_no,
                            "agent_name": ctx.agent_name,
                            "tool_name": tc.name,
                            "status": status,
                            "latency_ms": latency_ms,
                        },
                        level="ERROR" if status != "ok" else "DEFAULT",
                        status_message=(error or None) if status != "ok" else None,
                    ).end()
                tokens_recorded = True
                tool_msg = error if status != "ok" else json.dumps(output, ensure_ascii=False, default=str)
                convo.append({"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": str(tool_msg)[:6000]})

    # -------------------------------------------------------------- helpers
    def _trace_tracer(self):
        return get_tracer(self.settings)

    def _start_tool_span(self, ctx: AgentContext, tool_name: str, arguments: dict[str, Any]):
        scope = current_scope()
        tracer = self._trace_tracer()
        if not scope or not scope.trace_id or not tracer.enabled:
            return None
        return tracer.span(
            scope.trace_id,
            f"{ctx.agent_name}.{tool_name}",
            input=arguments,
            metadata={
                "run_id": ctx.run_id,
                "step_no": ctx.step_no + 1,
                "agent_name": ctx.agent_name,
                "tool_name": tool_name,
                "node_id": ctx.node_id or None,
            },
        )

    def _trace_event(self, ctx: AgentContext, name: str, metadata: dict[str, Any], *, level: str | None = None) -> None:
        scope = current_scope()
        tracer = self._trace_tracer()
        if not scope or not scope.trace_id or not tracer.enabled:
            return
        tracer.event(
            scope.trace_id,
            name,
            metadata={"run_id": ctx.run_id, "agent_name": ctx.agent_name, "node_id": ctx.node_id or None, **metadata},
            level=level,
        )

    def _record(
        self,
        ctx: AgentContext,
        *,
        tool_name: str | None = None,
        input: Any = None,
        output: Any = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        latency_ms: int = 0,
        status: str = "ok",
        error: str | None = None,
        cost_usd: float = 0.0,
    ) -> None:
        step_no = record_step(
            ctx.db,
            ctx.run_id,
            agent_name=ctx.agent_name,
            tool_name=tool_name,
            input=safe_json(input),
            output=safe_json(output),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            status=status,
            error=error,
            cost_usd=cost_usd,
        )
        ctx.step_no = step_no or (ctx.step_no + 1)
        ctx.tokens_used += int(tokens_in or 0) + int(tokens_out or 0)

    def _chat_with_retry(
        self,
        ctx: AgentContext,
        convo: list[dict[str, Any]],
        tool_schemas: list[dict[str, Any]] | None,
        temperature: float,
        max_tokens: int,
        expect_json: bool,
    ) -> LLMResponse:
        last_error: LLMError | None = None
        for attempt in range(1, self.max_llm_attempts + 1):
            try:
                return self.llm.chat(
                    self._tier(),
                    convo,
                    tools=tool_schemas,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    json_mode=expect_json and not tool_schemas,
                )
            except LLMError as exc:
                last_error = exc
                if not exc.retryable or attempt >= self.max_llm_attempts:
                    break
                self._sleep(min(16.0, 1.0 * (4 ** (attempt - 1))))
        self._record(ctx, status="error", error=str(last_error))
        raise last_error or LLMError("LLM 调用失败")

    def _tier(self) -> str:
        return self.tier

    def _execute_tool(self, ctx: AgentContext, spec: ToolSpec, arguments: dict[str, Any]) -> tuple[Any, str, str | None]:
        attempts = 1 if spec.write else self.readonly_tool_attempts
        last_error = ""
        for attempt in range(1, attempts + 1):
            try:
                args = dict(arguments or {})
                if "_raw" in args and len(args) == 1:
                    return None, "error", f"工具参数不是合法 JSON: {args['_raw']}"
                result = spec.handler(ctx, **args)
                return result, "ok", None
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < attempts:
                    self._sleep(0.5)
        return None, "error", last_error
