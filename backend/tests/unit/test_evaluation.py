"""评估指标纯函数单元测试（DEVELOPMENT_PLAN §12.1 评估集 v1）。"""

from app.services.evaluation import (
    classification_metrics,
    cosine_similarity,
    dedup_metrics,
    entity_prf,
    evidence_locatable,
    mean_or_none,
    not_found_rate,
    regression_gate,
)


def test_classification_metrics_accuracy_and_macro_f1():
    pairs = [("paper", "paper"), ("paper", "model"), ("model", "model"), ("other", "tool")]
    metrics = classification_metrics(pairs)
    assert metrics["cases"] == 4
    assert metrics["accuracy"] == 0.5
    assert metrics["per_class"]["paper"]["recall"] == 0.5
    assert metrics["per_class"]["model"]["f1"] == round(2 / 3, 4)
    assert 0 < metrics["macro_f1"] < 1


def test_classification_metrics_empty():
    metrics = classification_metrics([])
    assert metrics["cases"] == 0 and metrics["accuracy"] == 0.0 and metrics["macro_f1"] == 0.0


def test_entity_prf_micro_average():
    metrics = entity_prf([["OpenAI", "GPT-5"], ["Anthropic"]], [["openai", "GPT-5", "Claude"], ["Anthropic"]])
    assert metrics["tp"] == 3
    assert metrics["fp"] == 0
    assert metrics["fn"] == 1
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 0.75


def test_not_found_rate_detects_hallucinated_names():
    result = not_found_rate(["OpenAI", "Imaginary Labs"], "OpenAI released a new model today.")
    assert result["total"] == 2
    assert result["missing"] == ["Imaginary Labs"]
    assert result["grounded_rate"] == 0.5


def test_dedup_metrics_precision_recall():
    metrics = dedup_metrics([True, False, True, False], [True, False, False, True])
    assert metrics["tp"] == 1 and metrics["fp"] == 1 and metrics["fn"] == 1 and metrics["tn"] == 1
    assert metrics["precision"] == 0.5 and metrics["recall"] == 0.5
    assert metrics["accuracy"] == 0.5


def test_dedup_metrics_without_positive_samples():
    metrics = dedup_metrics([False, False], [False, False])
    assert metrics["precision"] is None and metrics["recall"] is None
    assert metrics["accuracy"] == 1.0


def test_evidence_locatable_reuses_substring_rule():
    source = "AI Radar 项目采用 pgvector 存储向量并支持混合检索。"
    points = [
        {"point": "使用 pgvector", "evidence": "采用 pgvector 存储向量"},
        {"point": "证据缺失", "evidence": "短"},
        {"point": "编造", "evidence": "这句话不在原文当中出现"},
    ]
    result = evidence_locatable(points, source)
    assert result["total"] == 3
    assert result["locatable"] == 1
    assert round(result["rate"], 4) == 0.3333
    assert len(result["dropped_reasons"]) == 2


def test_evidence_locatable_handles_empty_points():
    result = evidence_locatable([], "任意正文")
    assert result["total"] == 0 and result["rate"] == 0.0


def test_cosine_similarity_identity_and_orthogonal():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert cosine_similarity([], [1.0]) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 1.0]) == 0.0


def test_mean_or_none():
    assert mean_or_none([]) is None


def test_regression_gate_passes_without_batches():
    gate = regression_gate({"qa": {"status": "insufficient_batches"}}, threshold=0.05)
    assert gate["failed"] is False
    assert gate["skipped_tasks"] == ["qa"]
    assert gate["checked_tasks"] == 0


def test_regression_gate_flags_delta_beyond_threshold():
    report = {
        "qa": {"delta": -0.01, "regressed": False},
        "summary": {"delta": -0.08, "regressed": True},
    }
    gate = regression_gate(report, threshold=0.05)
    assert gate["failed"] is True
    assert gate["regressed_tasks"] == ["summary"]
    assert gate["checked_tasks"] == 2


def test_regression_gate_uses_custom_threshold():
    report = {"summary": {"delta": -0.08, "regressed": False}}
    assert regression_gate(report, threshold=0.1)["failed"] is False
    assert regression_gate(report, threshold=0.05)["failed"] is True
    assert mean_or_none([0.5, 1.0]) == 0.75
