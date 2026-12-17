"""阈值校准（TD-D01 / TD-D21）：用真实转载/同事件样本校准 L4 判重与事件归并阈值。

数据来源（二选一）：
1. 数据库（默认）：`eval_cases` 中 dedup 用例（多 chunk 最大相似度）+ 事件表同事件/跨事件样本；
2. 离线 JSONL（`--input`）：每行 {"similarity": 0.96, "duplicate": true}
   或 {"left": [[...]], "right": [[...]], "duplicate": true}（1024 维向量）。

用法（backend 目录）：
    python scripts/calibrate_thresholds.py                 # 校准 dedup + event，写 docs/threshold-calibration.json
    python scripts/calibrate_thresholds.py --task dedup --json
    python scripts/calibrate_thresholds.py --input pairs.jsonl --task dedup --dry-run

说明：
- 样本不足（< 20 对或正/负例 < 5）时只输出建议，并在 warnings 中提示「不可作为上线依据」；
- 脚本只读数据库，不修改 eval_cases / 阈值配置；确认后再更新 config 默认值或环境变量。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

ROOT = BACKEND_DIR.parent
DEFAULT_OUTPUT = ROOT / "docs" / "threshold-calibration.json"


# ------------------------------------------------------------------ 样本收集
def dedup_samples_from_db(db: Any, *, limit: int = 2000) -> tuple[list[bool], list[float], dict[str, Any]]:
    from sqlalchemy import select

    from app.db.models import ArticleChunk, EvalCase
    from app.pipeline.dedup import multi_chunk_similarity

    def embeddings(article_id: int) -> list[list[float]]:
        rows = db.scalars(
            select(ArticleChunk.embedding)
            .where(ArticleChunk.article_id == article_id)
            .order_by(ArticleChunk.chunk_index)
        ).all()
        return [list(value) for value in rows if value is not None]

    labels: list[bool] = []
    scores: list[float] = []
    skipped = 0
    cases = db.scalars(
        select(EvalCase).where(EvalCase.task_type == "dedup").order_by(EvalCase.id).limit(max(1, limit))
    ).all()
    for case in cases:
        ref = case.input_ref or {}
        left, right = int(ref.get("article_a") or 0), int(ref.get("article_b") or 0)
        left_vectors, right_vectors = embeddings(left), embeddings(right)
        if not left_vectors or not right_vectors:
            skipped += 1
            continue
        result = multi_chunk_similarity(left_vectors, right_vectors)
        labels.append(bool((case.expected or {}).get("duplicate")))
        scores.append(float(result["similarity"]))
    return labels, scores, {
        "source": "eval_cases.dedup",
        "cases": len(cases),
        "samples": len(labels),
        "positives": sum(1 for label in labels if label),
        "negatives": sum(1 for label in labels if not label),
        "skipped_missing_vectors": skipped,
    }


def dedup_samples_from_input(path: Path) -> tuple[list[bool], list[float], dict[str, Any]]:
    from app.pipeline.dedup import multi_chunk_similarity

    labels: list[bool] = []
    scores: list[float] = []
    skipped = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        label = bool(row.get("duplicate"))
        if "similarity" in row:
            similarity = float(row["similarity"])
        elif row.get("left") and row.get("right"):
            similarity = float(multi_chunk_similarity(row["left"], row["right"])["similarity"])
        else:
            skipped += 1
            continue
        labels.append(label)
        scores.append(similarity)
    return labels, scores, {
        "source": str(path),
        "samples": len(labels),
        "positives": sum(1 for label in labels if label),
        "negatives": sum(1 for label in labels if not label),
        "skipped_invalid_rows": skipped,
    }


def event_samples_from_db(
    db: Any, *, max_articles: int = 400, max_pairs: int = 400
) -> tuple[list[tuple[float, float, float, bool]], dict[str, Any]]:
    from sqlalchemy import select

    from app.agents.knowledge import jaccard, overlap_ratio, title_tokens
    from app.db.models import Article, ArticleChunk, ArticleEntity
    from app.pipeline.dedup import centroid_vector, cosine_similarity

    rows = db.execute(
        select(Article.id, Article.event_id, Article.category, Article.title)
        .where(Article.event_id.is_not(None), Article.duplicate_of.is_(None))
        .order_by(Article.id.desc())
        .limit(max(1, max_articles))
    ).all()
    if len(rows) < 4:
        return [], {"source": "events", "samples": 0, "reason": "可用文章不足"}
    article_ids = [int(row[0]) for row in rows]
    chunk_rows = db.execute(
        select(ArticleChunk.article_id, ArticleChunk.embedding)
        .where(ArticleChunk.article_id.in_(article_ids), ArticleChunk.embedding.is_not(None))
        .order_by(ArticleChunk.article_id, ArticleChunk.chunk_index)
    ).all()
    grouped_chunks: dict[int, list[list[float]]] = {}
    for article_id, embedding in chunk_rows:
        grouped_chunks.setdefault(int(article_id), []).append(list(embedding))
    vectors = {article_id: centroid_vector(chunks) for article_id, chunks in grouped_chunks.items()}
    entity_rows = db.execute(
        select(ArticleEntity.article_id, ArticleEntity.entity_id).where(ArticleEntity.article_id.in_(article_ids))
    ).all()
    entities: dict[int, set[int]] = {}
    for article_id, entity_id in entity_rows:
        entities.setdefault(int(article_id), set()).add(int(entity_id))

    info = {
        int(row[0]): {
            "event_id": int(row[1]),
            "category": str(row[2] or "other"),
            "tokens": title_tokens(str(row[3] or "")),
        }
        for row in rows
    }
    usable = [article_id for article_id in article_ids if vectors.get(article_id)]
    samples: list[tuple[float, float, float, bool]] = []

    def add_pair(left_id: int, right_id: int, label: bool) -> None:
        left_vec, right_vec = vectors[left_id], vectors[right_id]
        if not left_vec or not right_vec:
            return
        samples.append(
            (
                float(cosine_similarity(left_vec, right_vec)),
                float(jaccard(info[left_id]["tokens"], info[right_id]["tokens"])),
                float(overlap_ratio(entities.get(left_id, set()), entities.get(right_id, set()))),
                label,
            )
        )

    positives = 0
    by_event: dict[int, list[int]] = {}
    for article_id in usable:
        by_event.setdefault(info[article_id]["event_id"], []).append(article_id)
    for ids in by_event.values():
        for index, left in enumerate(ids):
            for right in ids[index + 1 :]:
                if positives >= max_pairs:
                    break
                add_pair(left, right, True)
                positives += 1
            if positives >= max_pairs:
                break
        if positives >= max_pairs:
            break

    negatives = 0
    for index, left in enumerate(usable):
        for right in usable[index + 1 :]:
            if negatives >= max_pairs:
                break
            if info[left]["event_id"] == info[right]["event_id"]:
                continue
            if info[left]["category"] != info[right]["category"]:
                continue
            add_pair(left, right, False)
            negatives += 1
        if negatives >= max_pairs:
            break

    return samples, {
        "source": "events + article_chunks + article_entities",
        "articles": len(usable),
        "samples": len(samples),
        "positives": positives,
        "negatives": negatives,
    }


# --------------------------------------------------------------------- report
def _warnings(meta: dict[str, Any]) -> list[str]:
    messages: list[str] = []
    samples = int(meta.get("samples") or 0)
    positives = int(meta.get("positives") or 0)
    negatives = int(meta.get("negatives") or 0)
    if samples < 20 or positives < 5 or negatives < 5:
        messages.append(
            f"样本不足（samples={samples}, positives={positives}, negatives={negatives}）："
            "建议结论仅作参考，扩大样本并人工复核后再作为上线阈值依据"
        )
    return messages


def build_report(
    *,
    dedup: tuple[list[bool], list[float], dict[str, Any]] | None,
    event: tuple[list[tuple[float, float, float, bool]], dict[str, Any]] | None,
    current_l4: float,
    current_event: float,
    title_min: float,
    entity_min: float,
) -> dict[str, Any]:
    from app.services.evaluation import best_event_threshold, best_threshold, sweep_event_threshold, sweep_threshold

    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "current": {
            "l4_duplicate_threshold": current_l4,
            "event_merge_similarity": current_event,
            "event_title_overlap_min": title_min,
            "event_entity_overlap_min": entity_min,
        },
        "warnings": [],
    }
    if dedup is not None:
        labels, scores, meta = dedup
        recommended = best_threshold(labels, scores)
        report["dedup"] = {
            **meta,
            "strategy": "multi_chunk_max + centroid",
            "recommended_threshold": recommended,
            "current_threshold": current_l4,
            "top": sorted(
                [row for row in sweep_threshold(labels, scores) if row["f1"] is not None],
                key=lambda row: (row["f1"], row["accuracy"]),
                reverse=True,
            )[:5],
        }
        report["warnings"].extend(_warnings(meta))
    if event is not None:
        samples, meta = event
        recommended = best_event_threshold(samples, title_min=title_min, entity_min=entity_min)
        report["event"] = {
            **meta,
            "rule": "sim>=t and (title>=title_min or entity>=entity_min) or title>=0.6",
            "recommended_threshold": recommended,
            "current_threshold": current_event,
            "top": sorted(
                [row for row in sweep_event_threshold(samples, title_min=title_min, entity_min=entity_min)
                 if row["balanced_accuracy"] is not None],
                key=lambda row: (row["balanced_accuracy"], row["f1"] or 0.0),
                reverse=True,
            )[:5],
        }
        report["warnings"].extend(_warnings(meta))
    return report


def _print_summary(report: dict[str, Any]) -> None:
    print(f"生成时间：{report['generated_at']}")
    for task in ("dedup", "event"):
        section = report.get(task)
        if not section:
            continue
        recommended = section.get("recommended_threshold")
        print(
            f"[{task}] 样本 {section.get('samples')}（正 {section.get('positives')} / 负 {section.get('negatives')}）；"
            f"当前阈值 {section.get('current_threshold')}；"
            f"建议阈值 {recommended.get('threshold') if recommended else 'N/A'}"
        )
        if recommended:
            print(
                "  - "
                + "，".join(
                    f"{key}={recommended.get(key)}"
                    for key in ("precision", "recall", "f1", "balanced_accuracy", "accuracy")
                    if recommended.get(key) is not None
                )
            )
    for message in report.get("warnings") or []:
        print(f"⚠️ {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Radar 去重/事件归并阈值校准（TD-D01/TD-D21）")
    parser.add_argument("--task", choices=("dedup", "event", "all"), default="all")
    parser.add_argument("--input", default="", help="离线 dedup 样本 JSONL（提供时不再读 eval_cases）")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="校准报告输出路径")
    parser.add_argument("--limit", type=int, default=2000, help="dedup 用例上限")
    parser.add_argument("--max-articles", type=int, default=400, help="事件样本最多文章数")
    parser.add_argument("--max-pairs", type=int, default=400, help="事件样本每类最多对数")
    parser.add_argument("--title-min", type=float, default=0.3)
    parser.add_argument("--entity-min", type=float, default=0.5)
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写报告文件")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    args = parser.parse_args()

    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from app.core.config import Settings

    settings = Settings()
    dedup = None
    event = None
    if args.task in ("dedup", "all"):
        if args.input:
            dedup = dedup_samples_from_input(Path(args.input))
        else:
            from app.db.session import SessionLocal

            with SessionLocal() as db:
                dedup = dedup_samples_from_db(db, limit=args.limit)
    if args.task in ("event", "all"):
        from app.db.session import SessionLocal

        with SessionLocal() as db:
            event = event_samples_from_db(db, max_articles=args.max_articles, max_pairs=args.max_pairs)

    report = build_report(
        dedup=dedup,
        event=event,
        current_l4=float(settings.l4_duplicate_threshold),
        current_event=float(settings.event_merge_similarity),
        title_min=float(args.title_min),
        entity_min=float(args.entity_min),
    )
    _print_summary(report)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.dry_run:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"报告已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
