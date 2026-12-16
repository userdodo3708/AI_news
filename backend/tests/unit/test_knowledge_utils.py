"""Knowledge Agent 纯函数单测（事件归并/主题 slug/证实状态/向量聚合）。"""

from app.agents.knowledge import (
    event_type_for,
    jaccard,
    mean_vector,
    normalize_key,
    overlap_ratio,
    title_tokens,
    topic_slug,
    verification_status,
)


def test_normalize_key_and_title_tokens_and_jaccard():
    assert normalize_key("OpenAI, Inc.") == "openaiinc"
    tokens = title_tokens("OpenAI releases GPT-5 model for agents")
    assert "openai" in tokens and "releases" in tokens
    assert jaccard({"a", "b"}, {"b", "c"}) == 1 / 3
    assert jaccard(set(), {"a"}) == 0.0
    assert overlap_ratio({1, 2}, {2, 3}) == 0.5


def test_mean_vector_average_and_invalid():
    assert mean_vector([[0.0, 0.0], [2.0, 4.0]]) == [1.0, 2.0]
    assert mean_vector([]) is None
    assert mean_vector([[0.0, 1.0], [1.0]]) is None


def test_verification_status_rules():
    assert verification_status([(1, 3), (2, 4)]) == "unverified"
    assert verification_status([(1, 2), (2, 3)]) == "corroborated"
    assert verification_status([(1, 1), (2, 2)]) == "confirmed"


def test_topic_slug_and_event_type():
    assert topic_slug("Agent Memory") == "agent-memory"
    assert topic_slug("智能 体") == "智能-体"
    assert topic_slug("") == ""
    assert event_type_for("paper") == "paper"
    assert event_type_for(None) == "other"
