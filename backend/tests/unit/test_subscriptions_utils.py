"""订阅匹配与通知纯函数单测。"""

import hashlib
import hmac
from types import SimpleNamespace

import pytest

from app.services.subscriptions import (
    SubscriptionError,
    article_matches,
    validate_subscription_payload,
    webhook_signature,
)


def _article(**overrides):
    base = dict(
        id=1,
        source_id=7,
        title="OpenAI 发布新模型",
        summary="A new model",
        summary_zh="新模型摘要",
        final_score=80.0,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _sub(**overrides):
    base = dict(
        id=1,
        target_type="source",
        source_id=7,
        topic_id=None,
        entity_id=None,
        keyword_query=None,
        min_score=60.0,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_validate_subscription_payload_accepts_targets():
    assert validate_subscription_payload({"target_type": "topic", "topic_id": 3})["topic_id"] == 3
    keyword = validate_subscription_payload({"target_type": "keyword", "keyword_query": " agent memory "})
    assert keyword["keyword_query"] == "agent memory"
    assert keyword["channel"] == "in_app" and keyword["min_score"] == 60.0
    # min_score=0 是合法值（不做分数过滤），不能被默认值覆盖
    assert validate_subscription_payload({"target_type": "keyword", "keyword_query": "x", "min_score": 0})["min_score"] == 0.0


@pytest.mark.parametrize(
    "payload",
    [
        {"target_type": "unknown"},
        {"target_type": "topic"},
        {"target_type": "keyword"},
        {"target_type": "source", "source_id": 1, "channel": "sms"},
        {"target_type": "source", "source_id": 1, "frequency": "hourly"},
        {"target_type": "source", "source_id": 1, "min_score": 101},
    ],
)
def test_validate_subscription_payload_rejects_invalid(payload):
    with pytest.raises(SubscriptionError):
        validate_subscription_payload(payload)


def test_article_matches_target_types_and_score():
    article = _article()
    assert article_matches(_sub(), article=article, topic_ids=set(), entity_ids=set())
    assert article_matches(_sub(target_type="topic", topic_id=5), article=article, topic_ids={5}, entity_ids=set())
    assert article_matches(_sub(target_type="entity", entity_id=9), article=article, topic_ids=set(), entity_ids={9})
    assert article_matches(
        _sub(target_type="keyword", keyword_query="openai 新模型"),
        article=article,
        topic_ids=set(),
        entity_ids=set(),
    )
    assert not article_matches(
        _sub(target_type="keyword", keyword_query="openai 不存在"),
        article=article,
        topic_ids=set(),
        entity_ids=set(),
    )
    assert not article_matches(_sub(min_score=90), article=article, topic_ids=set(), entity_ids=set())


def test_webhook_signature_matches_hmac_sha256():
    body = b'{"a": 1}'
    expected = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    assert webhook_signature("secret", body) == expected
    assert webhook_signature("", body) == ""
