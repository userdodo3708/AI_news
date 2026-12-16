"""Langfuse 轨迹埋点单元测试（Fake Client，无网络）：
- 未配置/初始化失败时降级 no-op
- T-01/T-04/T-05 等基础原语：span / generation / event / score、确定性 trace_id、截断与脱敏
- LLMClient 在 trace_scope 内自动创建 generation（T-04），suppress_auto_generation() 时交由调用方埋点
"""

from __future__ import annotations

import hashlib
import json

import httpx
import pytest

from app.agents.analyst import ScreenResult
from app.core.config import Settings
from app.core.llm import LLMClient, LLMError
from app.core.observability import (
    Tracer,
    configure_tracer,
    current_scope,
    get_tracer,
    suppress_auto_generation,
    trace_scope,
)
from app.runtime.context import AgentContext
from tests.fakes import FakeLLM, text_response


class FakeObs:
    _seq = 0

    def __init__(self, kwargs: dict) -> None:
        FakeObs._seq += 1
        self.id = f"obs-{FakeObs._seq}"
        self.kwargs = kwargs
        self.updates: list[dict] = []
        self.ended = False

    def update(self, **kwargs) -> None:
        self.updates.append(kwargs)

    def end(self) -> None:
        self.ended = True


class FakeLangfuse:
    def __init__(self) -> None:
        self.observations: list[FakeObs] = []
        self.events: list[dict] = []
        self.scores: list[dict] = []
        self.flushed = 0

    def create_trace_id(self, *, seed: str | None = None) -> str:
        return hashlib.sha1((seed or "").encode()).hexdigest()[:32]

    def start_observation(self, **kwargs) -> FakeObs:
        obs = FakeObs(kwargs)
        self.observations.append(obs)
        return obs

    def create_event(self, **kwargs) -> FakeObs:
        obs = FakeObs(kwargs)
        self.events.append(kwargs)
        return obs

    def create_score(self, **kwargs) -> None:
        self.scores.append(kwargs)

    def flush(self) -> None:
        self.flushed += 1


@pytest.fixture
def fake_tracer():
    client = FakeLangfuse()
    configure_tracer(Tracer(client=client, enabled=True))
    try:
        yield client
    finally:
        configure_tracer(None)


def test_disabled_tracer_is_noop_and_deterministic():
    tracer = Tracer(client=None, enabled=False)
    assert tracer.enabled is False
    tid = tracer.trace_id("ai-radar:run:1")
    assert len(tid) == 32 and tid == tracer.trace_id("ai-radar:run:1")
    assert tracer.span(tid, "x").id is None
    assert tracer.generation(tid, "g").id is None
    assert tracer.event(tid, "e").id is None
    tracer.score(tid, "human_faithfulness", 1.0)  # 不抛异常
    tracer.flush()


def test_span_generation_event_score_and_sanitization(fake_tracer):
    tracer = get_tracer()
    t0 = tracer.trace_id("ai-radar:run:42")
    assert t0 == hashlib.sha1(b"ai-radar:run:42").hexdigest()[:32]

    span = tracer.span(
        t0, "collector.crawl_source", input="x" * 5000,
        metadata={
            "source_key": "arxiv_cs_ai", "api_key": "secret-value", "github_token": "ghp_x",
            "tokens_used": 123, "token_budget": 60000,
        },
    )
    assert span.id and fake_tracer.observations[0].kwargs["as_type"] == "span"
    obs = fake_tracer.observations[0]
    assert obs.kwargs["trace_context"] == {"trace_id": t0}
    assert obs.kwargs["input"].endswith("…[truncated]") and len(obs.kwargs["input"]) < 4100
    assert obs.kwargs["metadata"]["api_key"] == "***" and obs.kwargs["metadata"]["source_key"] == "arxiv_cs_ai"
    assert obs.kwargs["metadata"]["github_token"] == "***"
    assert obs.kwargs["metadata"]["tokens_used"] == 123 and obs.kwargs["metadata"]["token_budget"] == 60000

    gen = tracer.generation(
        t0, "orchestrator.plan", model="deepseek-flash", input={"messages": []},
        metadata={"tier": "strong"}, usage_details={"input": 10, "output": 5}, version="v1",
    )
    gen.update(output="pong", usage_details={"input": 10, "output": 5, "total": 15}).end()
    g = fake_tracer.observations[1]
    assert g.kwargs["as_type"] == "generation" and g.kwargs["model"] == "deepseek-flash"
    assert g.updates[0]["output"] == "pong" and g.ended is True

    tracer.event(t0, "runtime.budget_exhausted", metadata={"run_id": 42}, level="WARNING")
    assert fake_tracer.events[0]["name"] == "runtime.budget_exhausted" and fake_tracer.events[0]["level"] == "WARNING"

    tracer.score(t0, "human_faithfulness", 1.0, data_type="NUMERIC", comment="pass", metadata={"review_id": 1})
    assert fake_tracer.scores[0]["trace_id"] == t0 and fake_tracer.scores[0]["name"] == "human_faithfulness"
    tracer.flush()
    assert fake_tracer.flushed >= 1


def test_trace_scope_nesting_and_suppress():
    root = trace_scope("t" * 32, run_id=1, agent="orchestrator", metadata={"node_id": "n1"})
    with root:
        assert current_scope().agent == "orchestrator" and current_scope().metadata["node_id"] == "n1"
        with trace_scope(None, agent="analyst", stage="analyze", prompt_version="analyst.v2"):
            s = current_scope()
            assert s.trace_id == "t" * 32 and s.run_id == 1 and s.agent == "analyst"
            assert s.stage == "analyze" and s.prompt_version == "analyst.v2"
            assert s.metadata["node_id"] == "n1" and s.suppress_llm_generation is False
            with suppress_auto_generation():
                assert current_scope().suppress_llm_generation is True
                assert current_scope().agent == "analyst"
            assert current_scope().suppress_llm_generation is False
        assert current_scope().agent == "orchestrator"
    assert current_scope() is None


def _llm_client(handler, *, error: bool = False) -> LLMClient:
    settings = Settings(
        _env_file=None,
        llm_strong_provider="openai",
        llm_strong_model="deepseek-flash",
        llm_strong_api_key="sk-test",
        llm_strong_base_url="https://api.example.com/v1",
    )
    return LLMClient(settings=settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_llm_client_creates_generation_scoped(fake_tracer):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "deepseek-flash",
                "choices": [{"message": {"content": "pong"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            },
        )

    client = _llm_client(handler)
    with trace_scope("a" * 32, run_id=7, agent="orchestrator", stage="plan", prompt_version="orch.v1"):
        resp = client.chat("strong", [{"role": "user", "content": "hi"}], json_mode=True)
    assert resp.text == "pong"
    assert len(fake_tracer.observations) == 1
    obs = fake_tracer.observations[0]
    assert obs.kwargs["name"] == "orchestrator.plan" and obs.kwargs["as_type"] == "generation"
    assert obs.kwargs["trace_context"] == {"trace_id": "a" * 32}
    assert obs.kwargs["metadata"]["prompt_version"] == "orch.v1" and obs.kwargs["metadata"]["tier"] == "strong"
    assert obs.kwargs["metadata"]["run_id"] == 7
    assert obs.updates[0]["usage_details"] == {"input": 12, "output": 3, "total": 15}
    assert obs.updates[0]["output"] == "pong" and obs.ended is True


def test_llm_client_suppressed_or_outside_scope_creates_nothing(fake_tracer):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "pong"}}], "usage": {}})

    client = _llm_client(handler)
    client.chat("strong", [{"role": "user", "content": "no scope"}])  # 作用域外：不埋点
    with trace_scope("b" * 32, agent="analyst", stage="analyze"):
        with suppress_auto_generation():
            client.chat("strong", [{"role": "user", "content": "suppressed"}])
    assert fake_tracer.observations == []


def test_llm_client_error_marks_generation_error(fake_tracer):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server error")

    client = _llm_client(handler)
    with trace_scope("c" * 32, agent="qa", stage="answer"):
        with pytest.raises(LLMError):
            client.chat("strong", [{"role": "user", "content": "q"}])
    obs = fake_tracer.observations[0]
    assert obs.kwargs["name"] == "qa.answer"
    assert obs.updates[0]["level"] == "ERROR" and obs.updates[0]["metadata"]["http_status"] == 500
    assert obs.ended is True


def test_analyst_explicit_stage_generation(fake_tracer):
    """Analyst 的 _llm_json 在 suppress_auto_generation 下显式上报 T-08 阶段 generation。"""
    from app.agents.analyst import AnalystAgent

    payload = json.dumps({"is_ai_relevant": True, "quality_hint": 88, "reason": "模型发布"}, ensure_ascii=False)
    agent = AnalystAgent(settings=Settings(_env_file=None), llm=FakeLLM([text_response(payload, tokens_in=100, tokens_out=20)]))
    ctx = AgentContext(agent_name="analyst", goal="t", run_id=9, db=None)
    with trace_scope("d" * 32, run_id=9, agent="analyst"):
        parsed, resp = agent._llm_json(
            ctx, tier="small", stage="screen", system="s", user="u" * 50, schema_cls=ScreenResult,
            trace_metadata={"raw_document_id": 42},
            trace_output_fn=lambda p: {"is_ai_relevant": p.is_ai_relevant, "quality_hint": p.quality_hint, "routed_to_deep_analysis": True},
        )
    assert parsed.is_ai_relevant is True and resp.tokens_in == 100
    obs = fake_tracer.observations[0]
    assert obs.kwargs["name"] == "analyst.screen" and obs.kwargs["as_type"] == "generation"
    assert obs.kwargs["metadata"]["raw_document_id"] == 42
    assert obs.kwargs["output"]["is_ai_relevant"] is True and obs.kwargs["output"]["routed_to_deep_analysis"] is True
    assert obs.kwargs["usage_details"] == {"input": 100, "output": 20, "total": 120}
    assert obs.ended is True


def test_agent_loop_emits_tool_spans_and_budget_events(fake_tracer):
    """T-03：每次工具调用产生 agent.tool span；T-05：预算/步数终止产生 runtime.* event。"""
    from app.runtime.errors import BudgetExceeded
    from app.runtime.loop import AgentLoop
    from app.runtime.tools import ToolRegistry
    from tests.fakes import tool_response

    reg = ToolRegistry()
    reg.register(
        "echo", "echo tool", {"type": "object", "properties": {"value": {"type": "string"}}},
        lambda ctx, value="": {"echo": value}, allowed_agents=["tester"],
    )
    llm = FakeLLM([tool_response("echo", {"value": "hi"}), text_response('{"ok": true}')])
    loop = AgentLoop(llm, reg, sleep=lambda _s: None)
    ctx = AgentContext(agent_name="tester", goal="t", run_id=5, token_budget=10_000, max_steps=5)
    with trace_scope("e" * 32, run_id=5, agent="tester"):
        res = loop.run(ctx, system_prompt="s", messages=[{"role": "user", "content": "go"}])
    assert res.output == {"ok": True}
    spans = [o for o in fake_tracer.observations if o.kwargs["as_type"] == "span"]
    assert len(spans) == 1 and spans[0].kwargs["name"] == "tester.echo"
    assert spans[0].kwargs["metadata"]["tool_name"] == "echo" and spans[0].ended is True
    assert spans[0].updates[0]["metadata"]["status"] == "ok"

    # 预算耗尽：T-05 runtime.budget_exhausted event
    llm2 = FakeLLM([tool_response("echo", {"value": "a"}, tokens_in=80, tokens_out=40)])
    with trace_scope("f" * 32, run_id=6, agent="tester"), pytest.raises(BudgetExceeded):
        AgentLoop(llm2, reg, sleep=lambda _s: None).run(
            AgentContext(agent_name="tester", goal="t", run_id=6, token_budget=100, max_steps=5),
            system_prompt="s",
            messages=[{"role": "user", "content": "go"}],
        )
    assert any(e["name"] == "runtime.budget_exhausted" for e in fake_tracer.events)
