"""评估指标计算（DEVELOPMENT_PLAN §12.1 评估集 v1）。

纯函数，不依赖数据库与网络，便于单测；由 `scripts/eval_regression.py` 调用。
覆盖：分类准确率/宏平均 F1、实体与关系 micro P/R/F1、去重精确率/召回率、
要点证据可定位率、实体名在原文中的可定位率。
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from statistics import mean
from typing import Any

from app.pipeline.dedup import cosine_similarity
from app.pipeline.evidence import normalize_text, validate_key_points

__all__ = [
    "best_event_threshold",
    "best_threshold",
    "classification_metrics",
    "cosine_similarity",
    "dedup_metrics",
    "entity_prf",
    "event_merge_decision",
    "evidence_locatable",
    "mean_or_none",
    "ndcg_at_k",
    "not_found_rate",
    "regression_gate",
    "spearman_correlation",
    "sweep_event_threshold",
    "sweep_threshold",
]


def classification_metrics(pairs: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """pairs = [(expected, predicted)]；返回 accuracy、macro_f1 与每个类别的 P/R/F1。"""
    total = len(pairs)
    if total == 0:
        return {"cases": 0, "accuracy": 0.0, "macro_f1": 0.0, "per_class": {}}
    labels = sorted({label for pair in pairs for label in pair if label})
    per_class: dict[str, dict[str, float]] = {}
    for label in labels:
        tp = sum(1 for expected, predicted in pairs if expected == label and predicted == label)
        fp = sum(1 for expected, predicted in pairs if expected != label and predicted == label)
        fn = sum(1 for expected, predicted in pairs if expected == label and predicted != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}
    correct = sum(1 for expected, predicted in pairs if expected == predicted)
    return {
        "cases": total,
        "accuracy": round(correct / total, 4),
        "macro_f1": round(mean([item["f1"] for item in per_class.values()]), 4) if per_class else 0.0,
        "per_class": per_class,
    }


def entity_prf(predicted_sets: Iterable[Iterable[str]], expected_sets: Iterable[Iterable[str]]) -> dict[str, Any]:
    """实体按「名称集合」做 micro 统计；名称统一 strip + lower。"""
    norm = lambda items: {str(item).strip().lower() for item in items if str(item).strip()}  # noqa: E731
    tp = fp = fn = 0
    for predicted, expected in zip(predicted_sets, expected_sets, strict=False):
        pred_set, exp_set = norm(predicted), norm(expected)
        tp += len(pred_set & exp_set)
        fp += len(pred_set - exp_set)
        fn += len(exp_set - pred_set)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def not_found_rate(names: Iterable[str], text: str) -> dict[str, Any]:
    """统计名称在原文中无法定位的比例（实体落地率 / 幻觉代理指标）。"""
    norm_text = normalize_text(text).lower()
    items = [str(name).strip() for name in names if str(name).strip()]
    missing = [name for name in items if normalize_text(name).lower() not in norm_text]
    total = len(items)
    return {
        "total": total,
        "missing": missing,
        "missing_rate": round(len(missing) / total, 4) if total else 0.0,
        "grounded_rate": round(1 - len(missing) / total, 4) if total else 0.0,
    }


def dedup_metrics(predictions: Sequence[bool], labels: Sequence[bool]) -> dict[str, Any]:
    """去重二分类：precision / recall / accuracy（正例 = 重复）。

    无正例（或未预测出正例）时 precision/recall 记为 None，避免把「样本缺失」误读为 0 分。
    """
    tp = sum(1 for pred, label in zip(predictions, labels, strict=False) if pred and label)
    fp = sum(1 for pred, label in zip(predictions, labels, strict=False) if pred and not label)
    fn = sum(1 for pred, label in zip(predictions, labels, strict=False) if not pred and label)
    tn = sum(1 for pred, label in zip(predictions, labels, strict=False) if not pred and not label)
    precision = round(tp / (tp + fp), 4) if tp + fp else None
    recall = round(tp / (tp + fn), 4) if tp + fn else None
    total = tp + fp + fn + tn
    return {
        "cases": total,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "accuracy": round((tp + tn) / total, 4) if total else 0.0,
    }


def evidence_locatable(points: Sequence[dict[str, Any]], source_text: str) -> dict[str, Any]:
    """要点证据可定位率：复用 Analyst 的逐字子串校验规则。"""
    valid, dropped = validate_key_points(list(points), source_text or "")
    total = len(valid) + len(dropped)
    return {
        "total": total,
        "locatable": len(valid),
        "rate": round(len(valid) / total, 4) if total else 0.0,
        "dropped_reasons": [item.get("reason") for item in dropped],
    }


def mean_or_none(values: Iterable[float]) -> float | None:
    items = [float(value) for value in values]
    return round(mean(items), 4) if items else None


def sweep_threshold(
    labels: Sequence[bool], scores: Sequence[float], thresholds: Sequence[float] | None = None
) -> list[dict[str, Any]]:
    """阈值扫描（TD-D01/TD-D21 校准）：预测 = score ≥ threshold，逐点给出 P/R/F1/accuracy。"""
    pairs = [(bool(label), float(score)) for label, score in zip(labels, scores, strict=False)]
    if not pairs:
        return []
    if thresholds is None:
        unique = sorted({round(score, 4) for _, score in pairs})
        thresholds = sorted({0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.92, 0.95, 0.97, 0.99, *unique})
    rows: list[dict[str, Any]] = []
    for threshold in thresholds:
        metrics = dedup_metrics([score >= float(threshold) for _, score in pairs], [label for label, _ in pairs])
        precision, recall = metrics["precision"], metrics["recall"]
        f1 = (
            round(2 * precision * recall / (precision + recall), 4)
            if precision is not None and recall is not None and (precision + recall) > 0
            else None
        )
        rows.append(
            {
                "threshold": round(float(threshold), 4),
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "accuracy": metrics["accuracy"],
                "tp": metrics["tp"],
                "fp": metrics["fp"],
                "fn": metrics["fn"],
                "tn": metrics["tn"],
            }
        )
    return rows


def best_threshold(
    labels: Sequence[bool], scores: Sequence[float], thresholds: Sequence[float] | None = None
) -> dict[str, Any] | None:
    """在扫描结果中选 F1 最高（并列时 accuracy、再阈值较高）的阈值；样本缺正/负例时返回 None。"""
    if len({bool(label) for label in labels}) < 2:
        return None
    rows = [row for row in sweep_threshold(labels, scores, thresholds) if row["f1"] is not None]
    if not rows:
        return None
    return max(rows, key=lambda row: (row["f1"], row["accuracy"], row["threshold"]))


def event_merge_decision(
    similarity: float,
    title_overlap: float,
    entity_overlap: float,
    *,
    sim_threshold: float,
    title_min: float = 0.3,
    entity_min: float = 0.5,
    title_only_min: float = 0.6,
) -> bool:
    """与 Knowledge Agent 事件归并规则保持一致（TD-D21 阈值校准共用）。"""
    return (similarity >= sim_threshold and (title_overlap >= title_min or entity_overlap >= entity_min)) or (
        title_overlap >= title_only_min
    )


def sweep_event_threshold(
    samples: Sequence[tuple[float, float, float, bool]],
    *,
    thresholds: Sequence[float] | None = None,
    title_min: float = 0.3,
    entity_min: float = 0.5,
) -> list[dict[str, Any]]:
    """事件归并阈值扫描：samples = (similarity, title_overlap, entity_overlap, label)。

    使用 balanced accuracy（正/负例召回均值）排序，避免负例远多于正例时偏向「全不合并」。
    """
    pairs = [(float(sim), float(title), float(entity), bool(label)) for sim, title, entity, label in samples]
    if not pairs:
        return []
    if thresholds is None:
        thresholds = [0.7, 0.75, 0.8, 0.82, 0.85, 0.88, 0.9, 0.92, 0.95, 0.97, 0.99]
    rows: list[dict[str, Any]] = []
    for threshold in thresholds:
        predictions = [
            event_merge_decision(sim, title, entity, sim_threshold=float(threshold), title_min=title_min, entity_min=entity_min)
            for sim, title, entity, _ in pairs
        ]
        labels = [label for *_, label in pairs]
        metrics = dedup_metrics(predictions, labels)
        positives = [pred for pred, label in zip(predictions, labels, strict=False) if label]
        negatives = [pred for pred, label in zip(predictions, labels, strict=False) if not label]
        recall_pos = (sum(1 for pred in positives if pred) / len(positives)) if positives else None
        recall_neg = (sum(1 for pred in negatives if not pred) / len(negatives)) if negatives else None
        balanced = (
            round((recall_pos + recall_neg) / 2, 4)
            if recall_pos is not None and recall_neg is not None
            else None
        )
        precision, recall = metrics["precision"], metrics["recall"]
        f1 = (
            round(2 * precision * recall / (precision + recall), 4)
            if precision is not None and recall is not None and (precision + recall) > 0
            else None
        )
        rows.append(
            {
                "threshold": round(float(threshold), 4),
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "balanced_accuracy": balanced,
                "accuracy": metrics["accuracy"],
                "tp": metrics["tp"],
                "fp": metrics["fp"],
                "fn": metrics["fn"],
                "tn": metrics["tn"],
            }
        )
    return rows


def best_event_threshold(
    samples: Sequence[tuple[float, float, float, bool]],
    *,
    thresholds: Sequence[float] | None = None,
    title_min: float = 0.3,
    entity_min: float = 0.5,
) -> dict[str, Any] | None:
    """选 balanced accuracy 最高（并列时 F1、再阈值较高）的事件归并阈值；缺正/负例返回 None。"""
    if len({bool(label) for *_, label in samples}) < 2:
        return None
    rows = [
        row
        for row in sweep_event_threshold(samples, thresholds=thresholds, title_min=title_min, entity_min=entity_min)
        if row["balanced_accuracy"] is not None
    ]
    if not rows:
        return None
    return max(
        rows,
        key=lambda row: (row["balanced_accuracy"], row["f1"] or 0.0, row["threshold"]),
    )


def _ranks(values: Sequence[float]) -> list[float]:
    """平均秩（并列取平均），用于 Spearman。"""
    order = sorted(range(len(values)), key=lambda idx: values[idx])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(order):
        end = index
        while end + 1 < len(order) and values[order[end + 1]] == values[order[index]]:
            end += 1
        average = (index + end) / 2 + 1
        for position in range(index, end + 1):
            ranks[order[position]] = average
        index = end + 1
    return ranks


def spearman_correlation(left: Sequence[float], right: Sequence[float]) -> float | None:
    """两组排序的 Spearman 相关系数；长度不一致或方差为 0 时返回 None。"""
    if len(left) != len(right) or len(left) < 2:
        return None
    rank_left = _ranks([float(v) for v in left])
    rank_right = _ranks([float(v) for v in right])
    mean_left = mean(rank_left)
    mean_right = mean(rank_right)
    numerator = sum((a - mean_left) * (b - mean_right) for a, b in zip(rank_left, rank_right, strict=False))
    denom_left = math.sqrt(sum((a - mean_left) ** 2 for a in rank_left))
    denom_right = math.sqrt(sum((b - mean_right) ** 2 for b in rank_right))
    if denom_left == 0 or denom_right == 0:
        return None
    return round(numerator / (denom_left * denom_right), 4)


def ndcg_at_k(ranked_ids: Sequence[int], relevance: Mapping[int, float], k: int = 10) -> float:
    """按 ranked_ids 计算 NDCG@k；relevance 为 article_id → 相关度（如归一化后的分数）。"""
    if not ranked_ids or not relevance:
        return 0.0
    k = max(1, k)
    dcg = 0.0
    for index, article_id in enumerate(ranked_ids[:k], start=1):
        gain = float(relevance.get(int(article_id), 0.0))
        dcg += gain / math.log2(index + 1)
    ideal = sorted((float(v) for v in relevance.values()), reverse=True)[:k]
    idcg = sum(gain / math.log2(index + 1) for index, gain in enumerate(ideal, start=1))
    return round(dcg / idcg, 4) if idcg else 0.0


def regression_gate(report: Mapping[str, Any], *, threshold: float = 0.05) -> dict[str, Any]:
    """把 `eval_regression.py --compare` 的批次对比结果转成 CI 门禁结论（TD-10）。

    - 没有可对比批次（insufficient_batches）视为跳过，不阻塞；
    - 任一任务 delta < -threshold（或已标记 regressed）即失败。
    返回 {"failed", "threshold", "regressed_tasks", "skipped_tasks", "checked_tasks"}。
    """
    regressed: list[str] = []
    skipped: list[str] = []
    checked = 0
    for task_type, item in (report or {}).items():
        if not isinstance(item, Mapping) or item.get("status") == "insufficient_batches":
            skipped.append(str(task_type))
            continue
        checked += 1
        delta = float(item.get("delta") or 0.0)
        if bool(item.get("regressed")) or delta < -abs(float(threshold)):
            regressed.append(str(task_type))
    return {
        "failed": bool(regressed),
        "threshold": abs(float(threshold)),
        "regressed_tasks": regressed,
        "skipped_tasks": skipped,
        "checked_tasks": checked,
    }
