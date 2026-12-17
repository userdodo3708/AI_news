"""阈值校准脚本测试（TD-D01/TD-D21）：离线样本解析与报告结构。"""

from __future__ import annotations

import json
from pathlib import Path

from tests.unit.test_eval_labels import _load

calibrate = _load("calibrate_thresholds")


def test_dedup_samples_from_input_jsonl(tmp_path: Path):
    path = tmp_path / "pairs.jsonl"
    rows = [
        {"similarity": 0.97, "duplicate": True},
        {"similarity": 0.66, "duplicate": False},
        {"left": [[1.0, 0.0], [0.0, 1.0]], "right": [[1.0, 0.0], [0.0, 1.0]], "duplicate": True},
        {"bad": "row"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    labels, scores, meta = calibrate.dedup_samples_from_input(path)
    assert labels == [True, False, True]
    assert scores[0] == 0.97 and scores[2] == 1.0
    assert meta["samples"] == 3 and meta["positives"] == 2 and meta["skipped_invalid_rows"] == 1


def test_build_report_contains_recommendations_and_warnings():
    dedup = (
        [True, True, False, False, False, False],
        [0.97, 0.93, 0.6, 0.5, 0.4, 0.3],
        {"samples": 6, "positives": 2, "negatives": 4},
    )
    event = (
        [
            (0.96, 0.5, 0.8, True),
            (0.93, 0.2, 0.6, True),
            (0.60, 0.1, 0.0, False),
            (0.70, 0.0, 0.0, False),
        ],
        {"samples": 4, "positives": 2, "negatives": 2},
    )
    report = calibrate.build_report(
        dedup=dedup, event=event, current_l4=0.95, current_event=0.85, title_min=0.3, entity_min=0.5
    )
    assert report["dedup"]["recommended_threshold"]["f1"] == 1.0
    assert report["dedup"]["current_threshold"] == 0.95
    assert report["event"]["recommended_threshold"]["threshold"] >= 0.9
    assert report["warnings"], "样本不足应给出告警，避免被误当作上线依据"
    json.dumps(report, ensure_ascii=False)  # 必须可 JSON 序列化
