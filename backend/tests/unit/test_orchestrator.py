"""Orchestrator 测试：意图识别、模板 DAG、schema 校验、LLM 规划回退、参数提取。"""

import json

import pytest
from pydantic import ValidationError

from app.agents.orchestrator import OrchestratorAgent, build_plan, detect_intent, extract_collect_params
from app.agents.schemas import OrchestratorOutput, Plan, PlanNode
from app.core.config import Settings
from app.runtime.context import AgentContext
from app.runtime.errors import PlanError
from tests.fakes import FakeLLM, text_response

FINAL_ACCEPTANCE_GOAL = "帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报"


@pytest.mark.parametrize(
    ("goal", "intent"),
    [
        (FINAL_ACCEPTANCE_GOAL, "composite"),
        ("帮我抓取 simonwillison 最新资讯，最多 2 条", "collect"),
        ("分析本周 AI Agent 趋势", "trend"),
        ("生成今天的每日简报", "report"),
        ("帮我做一次文章摘要分析", "analyze"),
        ("检索问答：什么是 RAG", "qa"),
        ("订阅追踪某个主题", "track"),
        ("帮我看看今天有什么新鲜事", None),
    ],
)
def test_detect_intent(goal, intent):
    assert detect_intent(goal) == intent


@pytest.mark.parametrize("intent", ["collect", "analyze", "trend", "report", "qa", "track", "composite"])
def test_build_plan_templates_are_valid(intent):
    out = build_plan(intent, "goal", Settings(_env_file=None))
    reparsed = OrchestratorOutput.model_validate(out.model_dump())
    assert reparsed.intent == intent and len(reparsed.plan.nodes) >= 1
    assert out.token_budget >= 1000 and out.max_steps >= 1


def test_composite_template_chain_and_review_flag():
    out = build_plan("composite", FINAL_ACCEPTANCE_GOAL, Settings(_env_file=None))
    assert [n.agent for n in out.plan.nodes] == ["collector", "analyst", "trend", "report", "reviewer"]
    assert out.plan.nodes[0].depends_on == []
    assert out.plan.nodes[1].depends_on == ["n1"]
    assert out.plan.nodes[2].depends_on == ["n2"]
    assert out.plan.nodes[3].depends_on == ["n3"]
    assert out.plan.nodes[4].depends_on == ["n4"]
    assert out.requires_human_review is True


def test_report_and_qa_templates_use_real_agents():
    report = build_plan("report", "生成每日简报", Settings(_env_file=None))
    assert [n.agent for n in report.plan.nodes] == ["report", "reviewer"]
    assert report.plan.nodes[0].params["report_type"] == "daily"
    weekly = build_plan("report", "生成本周周报", Settings(_env_file=None))
    assert weekly.plan.nodes[0].params["report_type"] == "weekly"

    qa = build_plan("qa", "什么是 RAG", Settings(_env_file=None))
    assert qa.plan.nodes[0].agent == "report" and qa.plan.nodes[0].action == "qa"
    assert qa.plan.nodes[0].params["question"] == "什么是 RAG"


def test_plan_rejects_cycles_and_unknown_dependencies():
    with pytest.raises(ValidationError):
        Plan(
            nodes=[
                PlanNode(id="a", agent="collector", action="x", depends_on=["b"]),
                PlanNode(id="b", agent="collector", action="y", depends_on=["a"]),
            ]
        )
    with pytest.raises(ValidationError):
        Plan(nodes=[PlanNode(id="a", agent="collector", action="x", depends_on=["missing"])])
    with pytest.raises(ValidationError):
        Plan(nodes=[])


def test_template_path_does_not_call_llm():
    llm = FakeLLM([])
    agent = OrchestratorAgent(settings=Settings(_env_file=None), llm=llm)
    ctx = AgentContext(agent_name="orchestrator", goal="帮我抓取最新资讯")
    out = agent.plan(ctx)
    assert out.intent == "collect" and llm.calls == []


def test_llm_fallback_for_unknown_goal_uses_strong_tier_and_tools():
    plan_json = {
        "intent": "collect",
        "plan": {"nodes": [{"id": "n1", "agent": "collector", "action": "collect", "params": {}, "depends_on": []}]},
        "token_budget": 30000,
        "max_steps": 30,
        "requires_human_review": False,
    }
    llm = FakeLLM([text_response(json.dumps(plan_json, ensure_ascii=False))])
    agent = OrchestratorAgent(settings=Settings(_env_file=None), llm=llm)
    out = agent.plan(AgentContext(agent_name="orchestrator", goal="帮我看看今天有什么新鲜事"))
    assert out.intent == "collect" and out.token_budget == 30000
    call = llm.calls[0]
    assert call["tier"] == "strong" and call["tools"]  # 带只读工具，走工具调用模式
    tool_names = [t["function"]["name"] for t in call["tools"]]
    assert "get_sources" in tool_names and "get_recent_stats" in tool_names


def test_llm_invalid_plan_raises_plan_error():
    llm = FakeLLM([text_response('{"intent": "collect", "plan": {"nodes": []}}')])
    agent = OrchestratorAgent(settings=Settings(_env_file=None), llm=llm)
    with pytest.raises(PlanError):
        agent.plan(AgentContext(agent_name="orchestrator", goal="帮我看看今天有什么新鲜事"))


def test_no_llm_and_unknown_goal_raises_plan_error():
    agent = OrchestratorAgent(settings=Settings(_env_file=None), llm=FakeLLM([], available=False))
    with pytest.raises(PlanError):
        agent.plan(AgentContext(agent_name="orchestrator", goal="帮我看看今天有什么新鲜事"))


def test_extract_collect_params_from_goal_and_db():
    class _Result:
        def all(self):
            return [
                type("S", (), {"config": {"seed_key": "simonwillison"}})(),
                type("S", (), {"config": {"seed_key": "arxiv_cs_ai"}})(),
            ]

    class _FakeDB:
        def scalars(self, _stmt):
            return _Result()

    params = extract_collect_params("抓取 Simon Willison 最新资讯，最多 2 条", _FakeDB())
    assert params == {"source_keys": ["simonwillison"], "max_items_per_source": 2}
    assert extract_collect_params("抓取最新资讯", _FakeDB()) == {}
