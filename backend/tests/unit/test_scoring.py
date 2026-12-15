import pytest

from app.services.scoring import (
    SCORING_VERSION,
    credibility_score,
    decide,
    final_score,
)


def test_version_is_recorded():
    assert SCORING_VERSION == "scoring_v1"


def test_credibility_tier_baselines():
    assert credibility_score(1) == 95.0
    assert credibility_score(2) == 75.0
    assert credibility_score(3) == 55.0
    assert credibility_score(4) == 45.0


def test_credibility_corroboration_and_caps():
    # 同一事件有 >=2 个独立 T1/T2 来源时 +5，且不超过 100
    assert credibility_score(1, independent_t1_t2_sources=2) == 100.0
    assert credibility_score(2, independent_t1_t2_sources=2) == 80.0
    assert credibility_score(2, independent_t1_t2_sources=1) == 75.0
    # 仅有 T3/T4 来源且无一手佐证时上限 60
    assert credibility_score(3) == 55.0
    assert credibility_score(4) == 45.0
    assert credibility_score(3) <= 60.0 and credibility_score(4) <= 60.0
    with pytest.raises(ValueError):
        credibility_score(5)


def test_final_score_weights():
    # 0.45*78 + 0.30*65 + 0.25*95 = 78.35
    assert final_score(78.0, 65.0, 95.0) == 78.35
    assert final_score(0, 0, 0) == 0.0
    assert final_score(100, 100, 100) == 100.0
    with pytest.raises(ValueError):
        final_score(101, 50, 50)


@pytest.mark.parametrize(
    ("score", "action", "deep", "entities", "knowledge", "report", "push"),
    [
        (39.99, "reject", False, False, False, False, False),
        (40.0, "metadata_only", True, False, False, False, False),
        (59.99, "metadata_only", True, False, False, False, False),
        (60.0, "standard", True, True, True, True, True),
        (74.99, "standard", True, True, True, True, True),
        (75.0, "featured", True, True, True, True, True),
    ],
)
def test_decision_thresholds(score, action, deep, entities, knowledge, report, push):
    d = decide(score)
    assert d.action == action
    assert d.deep_analysis is deep
    assert d.entity_topic_extraction is entities
    assert d.knowledge_ingest is knowledge
    assert d.report_candidate is report
    assert d.push_eligible is push


def test_push_eligibility_respects_subscription_min_score():
    assert decide(60.0, subscription_min_score=70.0).push_eligible is False
    assert decide(72.0, subscription_min_score=70.0).push_eligible is True
