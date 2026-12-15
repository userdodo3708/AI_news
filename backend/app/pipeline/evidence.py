"""要点证据校验：key_points[].evidence 必须是原文中可定位的片段（DEVELOPMENT_PLAN §6.2.3）。"""

from __future__ import annotations

from typing import Any

MIN_EVIDENCE_CHARS = 8


def normalize_text(text: str) -> str:
    return " ".join((text or "").split())


def validate_key_points(points: list[dict[str, Any]], source_text: str) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """返回 (通过校验的要点, 被丢弃的要点[附原因])。

    规则：要点与证据均非空；证据长度 ≥ MIN_EVIDENCE_CHARS；证据片段（空白归一化后）
    必须是原文的子串。未通过者丢弃，不进入 article.key_points。
    """
    norm_source = normalize_text(source_text)
    valid: list[dict[str, str]] = []
    dropped: list[dict[str, Any]] = []
    for raw in points or []:
        point = str(raw.get("point") or "").strip()
        evidence = str(raw.get("evidence") or "").strip()
        if not point:
            dropped.append({**raw, "reason": "缺少要点文本"})
            continue
        if len(evidence) < MIN_EVIDENCE_CHARS:
            dropped.append({**raw, "reason": "证据片段缺失或过短"})
            continue
        norm_evidence = normalize_text(evidence)
        if norm_evidence and norm_evidence in norm_source:
            valid.append({"point": point, "evidence": evidence})
        else:
            dropped.append({**raw, "reason": "证据片段未在原文中定位"})
    return valid, dropped
