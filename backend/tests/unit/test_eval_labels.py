"""评估标注工具纯函数测试（TD-10）：校验、序列化、按信源轮转扩量。"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).resolve().parents[2]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, BACKEND / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


eval_labels = _load("eval_labels")
eval_regression = _load("eval_regression")


def test_validate_payload_accepts_valid_tasks():
    assert eval_labels.validate_payload(
        {"task_type": "classification", "input_ref": {"article_id": 1}, "expected": {"category": "model"}}
    ) == []
    assert eval_labels.validate_payload(
        {"task_type": "dedup", "input_ref": {"article_a": 1, "article_b": 2}, "expected": {"duplicate": True}}
    ) == []
    assert eval_labels.validate_payload(
        {"task_type": "qa", "input_ref": {"query": "x"}, "expected": {"article_ids": [1, 2]}}
    ) == []
    assert eval_labels.validate_payload(
        {"task_type": "summary", "input_ref": {"article_id": 1}, "expected": {"key_points": 3}}
    ) == []
    assert eval_labels.validate_payload(
        {"task_type": "entity_extraction", "input_ref": {"article_id": 1}, "expected": {"entities": ["OpenAI"]}}
    ) == []
    assert eval_labels.validate_payload(
        {"task_type": "importance_rank", "input_ref": {"article_ids": [1, 2]}, "expected": {"ranking": [2, 1]}}
    ) == []


def test_validate_payload_rejects_bad_values():
    assert eval_labels.validate_payload({"task_type": "unknown", "input_ref": {"a": 1}, "expected": {"x": 1}})
    errors = eval_labels.validate_payload(
        {"task_type": "classification", "input_ref": {"a": 1}, "expected": {"category": "not-a-category"}}
    )
    assert any("classification" in message for message in errors)
    assert eval_labels.validate_payload(
        {"task_type": "dedup", "input_ref": {"a": 1}, "expected": {"duplicate": "yes"}}
    )
    assert eval_labels.validate_payload(
        {"task_type": "qa", "input_ref": {"q": "x"}, "expected": {"article_ids": []}}
    )
    assert eval_labels.validate_payload(
        {
            "task_type": "classification",
            "input_ref": {"a": 1},
            "expected": {"category": "model"},
            "label_source": "gold",
        }
    )


def test_payload_from_case_includes_prediction_and_label_source():
    case = SimpleNamespace(
        id=7,
        task_type="classification",
        input_ref={"article_id": 1},
        expected={"category": "model"},
        label_source="baseline",
        labeled_by=None,
        notes="基线",
    )
    row = eval_labels.payload_from_case(case, {"actual": {"predicted": "model"}, "score": 1.0})
    assert row["id"] == 7 and row["label_source"] == "baseline"
    assert row["predicted"] == {"predicted": "model"} and row["score"] == 1.0


def test_canonical_input_ref_is_order_insensitive():
    left = eval_labels.canonical_input_ref({"b": 2, "a": 1})
    right = eval_labels.canonical_input_ref({"a": 1, "b": 2})
    assert left == right


def test_balanced_pick_rotates_sources():
    articles = [
        SimpleNamespace(id=1, source_id=1),
        SimpleNamespace(id=2, source_id=1),
        SimpleNamespace(id=3, source_id=1),
        SimpleNamespace(id=4, source_id=2),
        SimpleNamespace(id=5, source_id=2),
        SimpleNamespace(id=6, source_id=3),
    ]
    picked = eval_regression.balanced_pick(articles, 4)
    assert [article.source_id for article in picked] == [1, 2, 3, 1]
    assert eval_regression.balanced_pick(articles, 0) == []
