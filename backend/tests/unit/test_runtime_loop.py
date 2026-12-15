"""Agent Loop 测试：工具调用、权限、预算/步数、重试、JSON 纠正、上下文压缩（无网络、无数据库）。"""

import pytest

from app.core.llm import LLMError
from app.runtime.context import AgentContext
from app.runtime.errors import (
    AgentOutputError,
    BudgetExceeded,
    MaxStepsExceeded,
    ToolPermissionError,
)
from app.runtime.loop import AgentLoop, compress_messages, estimate_tokens
from app.runtime.tools import ToolRegistry
from tests.fakes import FakeLLM, text_response, tool_response


def _registry(handler=None, *, write=False, allowed=("tester",)) -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        "echo",
        "echo tool",
        {"type": "object", "properties": {"value": {"type": "string"}}, "required": ["value"]},
        handler or (lambda ctx, value="": {"echo": value}),
        allowed_agents=allowed,
        write=write,
    )
    return reg


def _ctx(**kw) -> AgentContext:
    base = {"agent_name": "tester", "goal": "test goal", "token_budget": 10_000, "max_steps": 5}
    base.update(kw)
    return AgentContext(**base)


def test_tool_call_then_final_json():
    llm = FakeLLM([tool_response("echo", {"value": "hi"}), text_response('{"ok": true, "value": "hi"}')])
    loop = AgentLoop(llm, _registry(), sleep=lambda _s: None)
    res = loop.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert res.output == {"ok": True, "value": "hi"}
    assert res.steps_used == 2 and res.stopped_reason == "completed"
    assert res.tokens_used == 30  # 两次调用各 10+5
    # 第二次调用时消息中应包含工具结果
    tool_msgs = [m for m in llm.calls[1]["messages"] if m.get("role") == "tool"]
    assert tool_msgs and '"echo": "hi"' in tool_msgs[0]["content"]
    assert llm.calls[0]["tools"][0]["function"]["name"] == "echo"


def test_tool_permission_denied_is_reported_back_to_model():
    reg = _registry(allowed=("someone_else",))
    with pytest.raises(ToolPermissionError):
        reg.get("echo", "tester")
    llm = FakeLLM([tool_response("echo", {"value": "hi"}), text_response('{"ok": false}')])
    loop = AgentLoop(llm, reg, sleep=lambda _s: None)
    res = loop.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert res.output == {"ok": False}
    tool_msgs = [m for m in llm.calls[1]["messages"] if m.get("role") == "tool"]
    assert "无权调用" in tool_msgs[0]["content"]


def test_budget_exceeded():
    llm = FakeLLM([tool_response("echo", {"value": "a"}, tokens_in=80, tokens_out=40), text_response('{"never": 1}')])
    loop = AgentLoop(llm, _registry(), sleep=lambda _s: None)
    with pytest.raises(BudgetExceeded):
        loop.run(_ctx(token_budget=100), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert len(llm.calls) == 1


def test_max_steps_exceeded():
    llm = FakeLLM([tool_response("echo", {"value": "a"}), tool_response("echo", {"value": "b"})])
    loop = AgentLoop(llm, _registry(), sleep=lambda _s: None)
    with pytest.raises(MaxStepsExceeded):
        loop.run(_ctx(max_steps=1), system_prompt="sys", messages=[{"role": "user", "content": "go"}])


def test_readonly_tool_retried_but_write_tool_not():
    calls = {"n": 0}

    def flaky(ctx, value=""):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("temporary")
        return {"echo": value}

    llm = FakeLLM([tool_response("echo", {"value": "x"}), text_response('{"ok": true}')])
    loop = AgentLoop(llm, _registry(flaky), sleep=lambda _s: None)
    assert loop.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}]).output == {"ok": True}
    assert calls["n"] == 2

    write_calls = {"n": 0}

    def failing_write(ctx, value=""):
        write_calls["n"] += 1
        raise RuntimeError("db down")

    llm2 = FakeLLM([tool_response("echo", {"value": "x"}), text_response('{"ok": false}')])
    loop2 = AgentLoop(llm2, _registry(failing_write, write=True), sleep=lambda _s: None)
    res = loop2.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert res.output == {"ok": False} and write_calls["n"] == 1  # 写工具不自动重试


def test_invalid_json_gets_one_correction_then_fails():
    llm = FakeLLM([text_response("这不是 JSON"), text_response('{"fixed": true}')])
    loop = AgentLoop(llm, _registry(), sleep=lambda _s: None)
    res = loop.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert res.output == {"fixed": True} and res.steps_used == 2

    llm_bad = FakeLLM([text_response("bad"), text_response("still bad")])
    loop_bad = AgentLoop(llm_bad, _registry(), sleep=lambda _s: None)
    with pytest.raises(AgentOutputError):
        loop_bad.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])


def test_llm_retry_only_for_retryable_errors():
    sleeps: list[float] = []
    llm = FakeLLM(
        [text_response('{"ok": true}')],
        errors=[LLMError("net", retryable=True), None],
    )
    loop = AgentLoop(llm, _registry(), sleep=sleeps.append)
    res = loop.run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert res.output == {"ok": True}
    assert len(llm.calls) == 2 and sleeps == [1.0]

    llm2 = FakeLLM([text_response('{"ok": true}')], errors=[LLMError("bad request", retryable=False)])
    with pytest.raises(LLMError):
        AgentLoop(llm2, _registry(), sleep=lambda _s: None).run(_ctx(), system_prompt="sys", messages=[{"role": "user", "content": "go"}])
    assert len(llm2.calls) == 1


def test_compress_messages_preserves_tool_protocol_and_shrinks():
    messages: list[dict] = [{"role": "system", "content": "sys"}, {"role": "user", "content": "原始目标：抓取资讯"}]
    for i in range(12):
        messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "name": "echo", "arguments": {"i": i}}]})
        messages.append({"role": "tool", "tool_call_id": f"c{i}", "name": "echo", "content": "结果" * 400})
    before = estimate_tokens(messages)
    compressed, changed = compress_messages(messages, token_budget=before // 2, keep_recent_units=3)
    assert changed is True
    assert estimate_tokens(compressed) < before
    # 压缩后：每条带 tool_calls 的 assistant 后面都必须紧跟对应的 tool 消息（协议合法）
    for idx, m in enumerate(compressed):
        if m.get("tool_calls"):
            call_ids = [tc["id"] for tc in m["tool_calls"]]
            following = compressed[idx + 1 : idx + 1 + len(call_ids)]
            assert [f.get("tool_call_id") for f in following] == call_ids
    assert compressed[0]["role"] == "system" and "原始目标" in compressed[1]["content"]


def test_compress_noop_when_under_budget():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]
    out, changed = compress_messages(msgs, token_budget=10_000)
    assert changed is False and out is msgs
