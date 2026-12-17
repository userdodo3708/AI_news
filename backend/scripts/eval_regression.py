"""评估集 v1 回归脚本（DEVELOPMENT_PLAN §12.1、§12.3、§13）。

覆盖五类任务（每类可从现有库生成起步样本，结果写入 `eval_results`）：
- `qa`（检索召回）：以已分析文章标题为查询，期望命中原文，指标 Recall@K
- `summary`：要点证据在原文中的可定位率；`--judge` 时追加真实 LLM 忠实度判定
- `classification`：`--judge` 用中档模型重跑分类，与用例标注比对，指标 accuracy / macro-F1
- `entity_extraction`：实体名在原文中的落地率 + 关系两端是否属本文实体
- `dedup`：用已存 chunk 向量与 L4 阈值判定重复，指标 precision / recall / accuracy

用法（backend 目录）：
    .venv/Scripts/python.exe scripts/eval_regression.py --seed --task all \
        --database-url postgresql+psycopg://airadar@localhost:5432/airadar
    .venv/Scripts/python.exe scripts/eval_regression.py --task qa --top-k 5
    .venv/Scripts/python.exe scripts/eval_regression.py --task all --judge --limit 20 --json

说明：`--judge` 会真实调用 LLM（按 `LLM_MEDIUM` 档位）产生费用；不加时只跑规则/向量指标。
样本标注来源为「现有产出基线」（非人工金标），用途是同一批次内的回归对比，不能当作对外准确率。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TASKS = ("qa", "summary", "classification", "entity_extraction", "dedup", "importance_rank")
CATEGORIES = (
    "model",
    "paper",
    "tool",
    "open_source",
    "funding",
    "policy",
    "application",
    "infra",
    "research",
    "other",
)


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI Radar 评估集 v1 回归")
    parser.add_argument("--seed", action="store_true", help="从现有文章生成各类评测用例")
    parser.add_argument("--task", choices=(*TASKS, "all"), default="all", help="只跑指定任务，默认全部")
    parser.add_argument("--limit", type=int, default=20, help="每类最多评测条数")
    parser.add_argument("--top-k", type=int, default=5, help="检索 Recall@K")
    parser.add_argument("--judge", action="store_true", help="启用真实 LLM 判定（summary 忠实度 / classification 重跑 / importance_rank）")
    parser.add_argument("--compare", action="store_true", help="只输出各任务最近两个批次的对比报告")
    parser.add_argument("--fail-on-regression", action="store_true", help="对比出现回退时以退出码 2 结束（CI 门禁）")
    parser.add_argument("--max-regression", type=float, default=0.05, help="允许的最大回退幅度（默认 0.05）")
    parser.add_argument(
        "--label-source",
        choices=("auto", "human", "baseline", "all"),
        default="auto",
        help="--compare 使用的标注来源：auto=有金标用金标，否则全部；human/baseline 限定来源；all=全部（TD-10）",
    )
    parser.add_argument("--seed-limit", type=int, default=100, help="--seed 生成用例的目标规模（按信源轮转，默认 100）")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    return parser.parse_args()


# --------------------------------------------------------------------- helpers
def _source_text(db, article) -> str:  # noqa: ANN001
    """原文正文：优先 body_text，否则拼接该文章全部分块。"""
    if article.body_text:
        return article.body_text
    from sqlalchemy import select

    from app.db.models import ArticleChunk

    chunks = db.scalars(
        select(ArticleChunk.content).where(ArticleChunk.article_id == article.id).order_by(ArticleChunk.chunk_index)
    ).all()
    return "\n".join(chunks)


def _article_embeddings(db, article_id: int) -> list[list[float]]:  # noqa: ANN001
    from sqlalchemy import select

    from app.db.models import ArticleChunk

    values = db.scalars(
        select(ArticleChunk.embedding).where(ArticleChunk.article_id == article_id).order_by(ArticleChunk.chunk_index)
    ).all()
    return [list(value) for value in values if value is not None]


def _entity_names(db, article_id: int) -> list[str]:  # noqa: ANN001
    from sqlalchemy import select

    from app.db.models import ArticleEntity, Entity

    return list(
        db.scalars(
            select(Entity.canonical_name)
            .join(ArticleEntity, ArticleEntity.entity_id == Entity.id)
            .where(ArticleEntity.article_id == article_id)
            .order_by(Entity.canonical_name)
        ).all()
    )


def _relations(db, article_id: int) -> list[tuple[str, str, str]]:  # noqa: ANN001
    from sqlalchemy import select
    from sqlalchemy.orm import aliased

    from app.db.models import Entity, EntityRelation

    subject = aliased(Entity)
    obj = aliased(Entity)
    rows = db.execute(
        select(subject.canonical_name, EntityRelation.predicate, obj.canonical_name)
        .join(subject, EntityRelation.subject_id == subject.id)
        .join(obj, EntityRelation.object_id == obj.id)
        .where(EntityRelation.article_id == article_id)
    ).all()
    return [(str(s), str(p), str(o)) for s, p, o in rows]


def _case_keys(db, task_type: str) -> set[str]:  # noqa: ANN001
    from sqlalchemy import select

    from app.db.models import EvalCase

    return {json.dumps(case.input_ref or {}, ensure_ascii=False, sort_keys=True) for case in db.scalars(
        select(EvalCase).where(EvalCase.task_type == task_type)
    ).all()}


def _add_case(
    db, task_type: str, input_ref: dict[str, Any], expected: dict[str, Any], notes: str, keys: set[str],
    *, label_source: str = "baseline",
) -> bool:  # noqa: ANN001
    from app.db.models import EvalCase

    key = json.dumps(input_ref, ensure_ascii=False, sort_keys=True)
    if key in keys:
        return False
    db.add(
        EvalCase(
            task_type=task_type,
            input_ref=input_ref,
            expected=expected,
            notes=notes,
            label_source=label_source,
        )
    )
    keys.add(key)
    return True


def balanced_pick(articles: list[Any], limit: int) -> list[Any]:
    """按信源轮转挑选文章，避免单一信源占满评估集（TD-10 规模扩充）。"""
    buckets: dict[int, list[Any]] = {}
    order: list[int] = []
    for article in articles:
        source_id = int(article.source_id)
        if source_id not in buckets:
            buckets[source_id] = []
            order.append(source_id)
        buckets[source_id].append(article)
    picked: list[Any] = []
    while len(picked) < limit and order:
        for source_id in list(order):
            if buckets[source_id]:
                picked.append(buckets[source_id].pop(0))
                if len(picked) >= limit:
                    break
            if not buckets[source_id]:
                order.remove(source_id)
    return picked


def _analyzable_articles(db, limit: int) -> list[Any]:  # noqa: ANN001
    from sqlalchemy import select

    from app.db.models import Article

    rows = list(
        db.scalars(
            select(Article)
            .where(Article.status.in_(("analyzed", "reviewed")), Article.duplicate_of.is_(None))
            .order_by(Article.final_score.desc(), Article.id)
            .limit(max(limit * 8, 200))
        ).all()
    )
    return balanced_pick(rows, max(1, limit))


# ------------------------------------------------------------------------ seed
def seed(db, limit: int) -> dict[str, int]:  # noqa: ANN001
    created = {"qa": 0, "summary": 0, "classification": 0, "entity_extraction": 0, "dedup": 0, "importance_rank": 0}
    articles = _analyzable_articles(db, limit)

    qa_keys = _case_keys(db, "qa")
    for article in articles:
        created["qa"] += _add_case(
            db,
            "qa",
            {"query": (article.title or "")[:200], "filters": {"source_id": article.source_id}},
            {"article_ids": [article.id]},
            "检索召回自评：标题应命中原文",
            qa_keys,
        )

    summary_keys = _case_keys(db, "summary")
    for article in articles:
        if not article.key_points:
            continue
        created["summary"] += _add_case(
            db,
            "summary",
            {"article_id": article.id},
            {"key_points": len(article.key_points)},
            "要点证据可定位率（规则）；--judge 追加 LLM 忠实度",
            summary_keys,
        )

    classification_keys = _case_keys(db, "classification")
    for article in articles:
        if not article.category:
            continue
        created["classification"] += _add_case(
            db,
            "classification",
            {"article_id": article.id},
            {"category": article.category},
            "自洽基线：以现有分类结果作为标注，需人工复核后转为金标",
            classification_keys,
        )

    entity_keys = _case_keys(db, "entity_extraction")
    for article in articles:
        names = _entity_names(db, article.id)
        if not names:
            continue
        created["entity_extraction"] += _add_case(
            db,
            "entity_extraction",
            {"article_id": article.id},
            {"entities": names},
            "实体落地率基线：实体名应可在原文定位；关系两端应属本文实体",
            entity_keys,
        )

    dedup_keys = _case_keys(db, "dedup")
    from sqlalchemy import select

    from app.db.models import Article

    duplicates = list(
        db.scalars(
            select(Article)
            .where(Article.duplicate_of.is_not(None))
            .order_by(Article.id.desc())
            .limit(max(1, limit))
        ).all()
    )
    max_pairs_positive = max(1, limit)
    for article in duplicates:
        created["dedup"] += _add_case(
            db,
            "dedup",
            {"article_a": int(article.duplicate_of), "article_b": int(article.id)},
            {"duplicate": True},
            "正例：L4 已判重（duplicate_of）；需人工复核后转金标",
            dedup_keys,
        )
    # 同一事件内被合并的文章也作为近重复正例（有 chunk 向量，可直接用于阈值校准）
    event_rows = db.execute(
        select(Article.event_id, Article.id)
        .where(Article.event_id.is_not(None), Article.duplicate_of.is_(None))
        .order_by(Article.event_id, Article.id)
    ).all()
    grouped: dict[int, list[int]] = {}
    for event_id, article_id in event_rows:
        grouped.setdefault(int(event_id), []).append(int(article_id))
    event_pairs = 0
    for ids_in_event in grouped.values():
        if len(ids_in_event) < 2:
            continue
        for index, left in enumerate(ids_in_event):
            for right in ids_in_event[index + 1 :]:
                if event_pairs >= max_pairs_positive:
                    break
                if _add_case(
                    db,
                    "dedup",
                    {"article_a": left, "article_b": right},
                    {"duplicate": True},
                    "正例：同一事件归并（近重复代理标签）；需人工复核后转金标",
                    dedup_keys,
                ):
                    event_pairs += 1
                    created["dedup"] += 1
            if event_pairs >= max_pairs_positive:
                break
        if event_pairs >= max_pairs_positive:
            break
    ids = [int(article.id) for article in articles]
    pair_count = 0
    max_pairs = max(1, limit)
    for index, left in enumerate(ids):
        for right in ids[index + 1 :]:
            if pair_count >= max_pairs:
                break
            if _add_case(
                db,
                "dedup",
                {"article_a": left, "article_b": right},
                {"duplicate": False},
                "负例：不同文章（同批未判重）；需人工复核后转金标",
                dedup_keys,
            ):
                pair_count += 1
                created["dedup"] += 1
        if pair_count >= max_pairs:
            break

    importance_keys = _case_keys(db, "importance_rank")
    if articles:
        ranked_ids = [int(a.id) for a in sorted(articles, key=lambda a: float(a.final_score or 0), reverse=True)]
        created["importance_rank"] += _add_case(
            db,
            "importance_rank",
            {"article_ids": ranked_ids},
            {"ranking": ranked_ids},
            "以现有 final_score 排序为基线；--judge 时用 LLM 重新打分并计算 Spearman / NDCG@10",
            importance_keys,
        )

    db.commit()
    return created

# ------------------------------------------------------------------------- run
def _load_cases(db, task_type: str, limit: int) -> list[Any]:  # noqa: ANN001
    from sqlalchemy import select

    from app.db.models import EvalCase

    return list(
        db.scalars(select(EvalCase).where(EvalCase.task_type == task_type).order_by(EvalCase.id).limit(max(1, limit))).all()
    )


def _write_result(db, case, *, model_version: str, prompt_version: str | None, actual: dict, score: float | None) -> None:  # noqa: ANN001
    from app.db.models import EvalResult

    db.add(
        EvalResult(
            eval_case_id=case.id,
            model_version=model_version,
            prompt_version=prompt_version,
            actual=actual,
            score=score,
        )
    )


def run_qa(db, settings, limit: int, top_k: int) -> dict[str, Any]:  # noqa: ANN001
    from app.services.evaluation import mean_or_none
    from app.services.search import SearchError, SearchFilters, hybrid_search

    rows: list[dict[str, Any]] = []
    for case in _load_cases(db, "qa", limit):
        query = str((case.input_ref or {}).get("query") or "")
        expected = [int(x) for x in ((case.expected or {}).get("article_ids") or [])]
        filters = (case.input_ref or {}).get("filters") or {}
        try:
            result = hybrid_search(
                db,
                settings,
                query,
                filters=SearchFilters(
                    source_id=filters.get("source_id"),
                    category=filters.get("category"),
                    min_score=filters.get("min_score"),
                ),
                top_k=top_k,
            )
            hits = [int(item["article_id"]) for item in result["results"]]
            vector_ok = result["vector_ok"]
        except SearchError as exc:
            rows.append({"case_id": case.id, "query": query[:80], "score": 0.0, "error": str(exc)})
            continue
        score = 1.0 if any(aid in hits for aid in expected) else 0.0
        rows.append({"case_id": case.id, "query": query[:80], "expected": expected, "hits": hits[:top_k], "score": score})
        _write_result(
            db,
            case,
            model_version=settings.embedding_model if vector_ok else "keyword_only",
            prompt_version=None,
            actual={"hits": hits, "vector_ok": vector_ok},
            score=score,
        )
    db.commit()
    return {
        "task": "qa",
        "cases": len(rows),
        "metrics": {"recall_at_k": mean_or_none([row["score"] for row in rows]) or 0.0, "top_k": top_k},
        "rows": rows,
    }


def _judge_summary(client, article, points: list[dict[str, Any]]) -> float | None:  # noqa: ANN001
    """用中档模型判定要点是否被证据支持，返回忠实度（0~1）。"""
    from app.core.llm import LLMError, extract_json

    payload = [{"index": idx + 1, "point": p.get("point"), "evidence": p.get("evidence")} for idx, p in enumerate(points)]
    messages = [
        {
            "role": "system",
            "content": "你是严格的编辑。判断每条要点的证据是否足以支持该要点，只输出 JSON：{\"unsupported\": [序号]}。",
        },
        {
            "role": "user",
            "content": json.dumps(
                {"summary": article.summary_zh or article.summary, "key_points": payload},
                ensure_ascii=False,
            ),
        },
    ]
    try:
        resp = client.chat("medium", messages, max_tokens=512, temperature=0.0, json_mode=True)
        data = extract_json(resp.text)
    except LLMError:
        return None
    bad = data.get("unsupported")
    if not isinstance(bad, list):
        return None
    bad_indexes = {int(item) for item in bad if str(item).isdigit() or isinstance(item, int)}
    supported = len([p for idx, p in enumerate(points, start=1) if idx not in bad_indexes])
    return round(supported / len(points), 4) if points else None


def run_summary(db, settings, limit: int, judge: bool, client=None) -> dict[str, Any]:  # noqa: ANN001
    from app.db.models import Article
    from app.services.evaluation import evidence_locatable, mean_or_none

    rows: list[dict[str, Any]] = []
    for case in _load_cases(db, "summary", limit):
        article_id = int((case.input_ref or {}).get("article_id") or 0)
        article = db.get(Article, article_id)
        if article is None:
            continue
        source = _source_text(db, article)
        points = list(article.key_points or [])
        locatable = evidence_locatable(points, source)
        score = locatable["rate"]
        actual: dict[str, Any] = {
            "locatable": locatable["locatable"],
            "total": locatable["total"],
            "dropped_reasons": locatable["dropped_reasons"],
        }
        if judge and client is not None and points:
            faithfulness = _judge_summary(client, article, points)
            actual["faithfulness"] = faithfulness
            if faithfulness is not None:
                score = min(score, faithfulness)
        rows.append({"case_id": case.id, "article_id": article_id, "score": score, "actual": actual})
        _write_result(
            db,
            case,
            model_version=article.model_version or "rule_based",
            prompt_version=article.prompt_version,
            actual=actual,
            score=score,
        )
    db.commit()
    locatable_rates = [
        row["actual"]["locatable"] / row["actual"]["total"] for row in rows if row["actual"]["total"]
    ]
    faithfulness = [row["actual"]["faithfulness"] for row in rows if row["actual"].get("faithfulness") is not None]
    return {
        "task": "summary",
        "cases": len(rows),
        "metrics": {
            "evidence_locatable_rate": mean_or_none(locatable_rates) or 0.0,
            "faithfulness": mean_or_none(faithfulness),
        },
        "rows": rows,
    }


def _classify(client, article) -> tuple[str | None, str | None]:  # noqa: ANN001
    from app.core.llm import LLMError, extract_json

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "你是 AI 资讯分类器。从以下类别中选出唯一最合适的一项："
                + "、".join(CATEGORIES)
                + "。只输出 JSON：{\"category\": \"类别\"}。"
            ),
        },
        {
            "role": "user",
            "content": f"标题：{article.title}\n摘要：{article.summary_zh or article.summary}",
        },
    ]
    last_error: str | None = None
    for _ in range(2):
        try:
            resp = client.chat("medium", messages, max_tokens=512, temperature=0.0, json_mode=True)
        except LLMError as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            messages = [*messages[:2], {"role": "user", "content": "请只输出 JSON，不要任何解释或前后缀。"}]
            continue
        try:
            data = extract_json(resp.text)
        except LLMError as exc:
            last_error = f"{type(exc).__name__}: {exc}；原始输出={resp.text[:120]!r}"
            messages = [*messages[:2], {"role": "user", "content": "请只输出 JSON，不要任何解释或前后缀。"}]
            continue
        category = str(data.get("category") or "").strip().lower()
        return (category if category in CATEGORIES else "other"), None
    return None, last_error or "重试 2 次仍未取得 JSON"


def run_classification(db, settings, limit: int, judge: bool, client=None) -> dict[str, Any]:  # noqa: ANN001
    from app.db.models import Article
    from app.services.evaluation import classification_metrics

    if not judge or client is None:
        return {
            "task": "classification",
            "cases": 0,
            "skipped": True,
            "metrics": {},
            "rows": [],
            "note": "classification 需 --judge 用真实 LLM 重跑预测后再与标注比对",
        }
    pairs: list[tuple[str, str]] = []
    rows: list[dict[str, Any]] = []
    for case in _load_cases(db, "classification", limit):
        article_id = int((case.input_ref or {}).get("article_id") or 0)
        article = db.get(Article, article_id)
        expected = str((case.expected or {}).get("category") or "").strip().lower()
        if article is None or not expected:
            rows.append({"case_id": case.id, "article_id": article_id, "error": "文章缺失或标注为空"})
            continue
        predicted, error = _classify(client, article)
        if predicted is None:
            rows.append({"case_id": case.id, "article_id": article_id, "error": error or "LLM 未返回类别"})
            continue
        pairs.append((expected, predicted))
        rows.append({"case_id": case.id, "article_id": article_id, "expected": expected, "predicted": predicted})
        _write_result(
            db,
            case,
            model_version=settings.llm("medium").model,
            prompt_version=article.prompt_version,
            actual={"expected": expected, "predicted": predicted},
            score=1.0 if expected == predicted else 0.0,
        )
    db.commit()
    return {"task": "classification", "cases": len(rows), "metrics": classification_metrics(pairs), "rows": rows}


def run_entities(db, settings, limit: int) -> dict[str, Any]:  # noqa: ANN001
    from app.db.models import Article
    from app.services.evaluation import mean_or_none, not_found_rate

    rows: list[dict[str, Any]] = []
    for case in _load_cases(db, "entity_extraction", limit):
        article_id = int((case.input_ref or {}).get("article_id") or 0)
        article = db.get(Article, article_id)
        if article is None:
            continue
        names = _entity_names(db, article_id)
        relations = _relations(db, article_id)
        source = _source_text(db, article)
        grounded = not_found_rate(names, source)
        name_set = {name.strip().lower() for name in names}
        valid_relations = [rel for rel in relations if rel[0].strip().lower() in name_set and rel[2].strip().lower() in name_set]
        relation_rate = round(len(valid_relations) / len(relations), 4) if relations else None
        actual = {
            "entities": len(names),
            "entity_grounded_rate": grounded["grounded_rate"],
            "missing_entities": grounded["missing"],
            "relations": len(relations),
            "relation_valid_rate": relation_rate,
        }
        rows.append({"case_id": case.id, "article_id": article_id, "score": grounded["grounded_rate"], "actual": actual})
        _write_result(
            db,
            case,
            model_version=article.model_version or "rule_based",
            prompt_version=article.prompt_version,
            actual=actual,
            score=grounded["grounded_rate"],
        )
    db.commit()
    return {
        "task": "entity_extraction",
        "cases": len(rows),
        "metrics": {
            "entity_grounded_rate": mean_or_none([row["actual"]["entity_grounded_rate"] for row in rows]) or 0.0,
            "relation_valid_rate": mean_or_none(
                [row["actual"]["relation_valid_rate"] for row in rows if row["actual"]["relation_valid_rate"] is not None]
            ),
        },
        "rows": rows,
    }


def run_importance_rank(db, settings, limit: int, judge: bool, client=None) -> dict[str, Any]:  # noqa: ANN001
    from app.db.models import Article
    from app.services.evaluation import mean_or_none, ndcg_at_k, spearman_correlation

    if not judge or client is None:
        return {
            "task": "importance_rank",
            "cases": 0,
            "skipped": True,
            "metrics": {},
            "rows": [],
            "note": "importance_rank 需 --judge 用真实 LLM 重新打分后与基线排序比对",
        }
    rows: list[dict[str, Any]] = []
    spearman_values: list[float] = []
    ndcg_values: list[float] = []
    for case in _load_cases(db, "importance_rank", limit):
        ids = [int(item) for item in (case.input_ref or {}).get("article_ids") or []]
        expected_ranking = [int(item) for item in (case.expected or {}).get("ranking") or []]
        articles = [db.get(Article, article_id) for article_id in ids]
        articles = [article for article in articles if article is not None]
        if len(articles) < 2:
            rows.append({"case_id": case.id, "error": "可用文章不足 2 篇"})
            continue
        payload = [
            {
                "article_id": int(article.id),
                "title": article.title,
                "summary": (article.summary_zh or article.summary or "")[:300],
            }
            for article in articles
        ]
        messages = [
            {
                "role": "system",
                "content": (
                    "你是 AI 资讯重要性评审。按行业影响给每篇资讯打 0-100 的重要性分数。"
                    "只输出 JSON：{\"scores\": [{\"article_id\": 1, \"score\": 0}]}。"
                ),
            },
            {"role": "user", "content": json.dumps({"articles": payload}, ensure_ascii=False)},
        ]
        try:
            resp = client.chat("medium", messages, max_tokens=1024, temperature=0.0, json_mode=True)
            data = json.loads(resp.text.strip()) if resp.text.strip().startswith("{") else None
            if data is None:
                from app.core.llm import extract_json

                data = extract_json(resp.text)
        except Exception as exc:  # noqa: BLE001
            rows.append({"case_id": case.id, "error": f"{type(exc).__name__}: {exc}"[:200]})
            continue
        predicted: dict[int, float] = {}
        for item in data.get("scores") or []:
            if not isinstance(item, dict):
                continue
            try:
                predicted[int(item["article_id"])] = float(item["score"])
            except (KeyError, TypeError, ValueError):
                continue
        if len(predicted) < 2:
            rows.append({"case_id": case.id, "error": "LLM 返回的有效打分不足"})
            continue
        predicted_ranking = sorted(predicted, key=lambda aid: predicted[aid], reverse=True)
        common = [aid for aid in expected_ranking if aid in predicted]
        expected_weight = {aid: float(len(expected_ranking) - index) for index, aid in enumerate(expected_ranking)}
        spearman = spearman_correlation(
            [predicted[aid] for aid in common], [expected_weight[aid] for aid in common]
        )
        relevance = {aid: 1.0 / (index + 1) for index, aid in enumerate(expected_ranking)}
        ndcg = ndcg_at_k(predicted_ranking, relevance, k=10)
        score = spearman
        if spearman is not None:
            spearman_values.append(spearman)
        ndcg_values.append(ndcg)
        rows.append(
            {
                "case_id": case.id,
                "articles": len(predicted),
                "spearman": spearman,
                "ndcg_at_10": ndcg,
                "predicted_ranking": predicted_ranking[:10],
                "expected_ranking": expected_ranking[:10],
            }
        )
        _write_result(
            db,
            case,
            model_version=settings.llm("medium").model,
            prompt_version="importance_eval.v1",
            actual={
                "spearman": spearman,
                "ndcg_at_10": ndcg,
                "predicted_ranking": predicted_ranking,
                "expected_ranking": expected_ranking,
            },
            score=score,
        )
    db.commit()
    return {
        "task": "importance_rank",
        "cases": len(rows),
        "metrics": {
            "spearman": mean_or_none(spearman_values),
            "ndcg_at_10": mean_or_none(ndcg_values),
        },
        "rows": rows,
    }


def compare_batches(db, *, threshold: float = 0.05, label_source: str | None = None) -> dict[str, Any]:  # noqa: ANN001
    """按 (model_version, prompt_version) 分批，对比各任务最近两个批次的平均分。

    label_source 非空时只对比该标注来源（如 human 金标）；为空表示全部用例。
    """
    from sqlalchemy import func, select

    from app.db.models import EvalCase, EvalResult

    stmt = (
        select(
            EvalCase.task_type,
            EvalResult.model_version,
            EvalResult.prompt_version,
            func.avg(EvalResult.score),
            func.count(),
            func.max(EvalResult.id),
        )
        .join(EvalResult, EvalResult.eval_case_id == EvalCase.id)
        .group_by(EvalCase.task_type, EvalResult.model_version, EvalResult.prompt_version)
        .order_by(func.max(EvalResult.id))
    )
    if label_source:
        stmt = stmt.where(EvalCase.label_source == label_source)
    grouped = db.execute(stmt).all()
    by_task: dict[str, list[dict[str, Any]]] = {}
    for task_type, model_version, prompt_version, avg_score, count, last_id in grouped:
        by_task.setdefault(str(task_type), []).append(
            {
                "model_version": model_version,
                "prompt_version": prompt_version,
                "mean_score": round(float(avg_score or 0), 4),
                "cases": int(count),
                "last_id": int(last_id),
            }
        )
    report: dict[str, Any] = {}
    for task_type, batches in by_task.items():
        batches = sorted(batches, key=lambda item: item["last_id"])
        if len(batches) < 2:
            report[task_type] = {"status": "insufficient_batches", "batches": batches}
            continue
        previous, latest = batches[-2], batches[-1]
        delta = round(latest["mean_score"] - previous["mean_score"], 4)
        report[task_type] = {
            "previous": previous,
            "latest": latest,
            "delta": delta,
            "regressed": delta < -abs(threshold),
            "label_source": label_source or "all",
        }
    return report


def resolve_label_source(db, requested: str) -> str | None:  # noqa: ANN001
    """auto：存在人工金标时只用金标对比（更严格），否则退回全部（含 baseline）。"""
    from sqlalchemy import func, select

    from app.db.models import EvalCase

    if requested in ("human", "baseline"):
        return requested
    if requested == "all":
        return None
    human_cases = db.scalar(select(func.count()).select_from(EvalCase).where(EvalCase.label_source == "human")) or 0
    return "human" if int(human_cases) > 0 else None


def run_dedup(db, settings, limit: int) -> dict[str, Any]:  # noqa: ANN001
    from app.pipeline.dedup import multi_chunk_similarity
    from app.services.evaluation import dedup_metrics

    predictions: list[bool] = []
    labels: list[bool] = []
    rows: list[dict[str, Any]] = []
    for case in _load_cases(db, "dedup", limit):
        ref = case.input_ref or {}
        left, right = int(ref.get("article_a") or 0), int(ref.get("article_b") or 0)
        label = bool((case.expected or {}).get("duplicate"))
        left_vectors, right_vectors = _article_embeddings(db, left), _article_embeddings(db, right)
        if not left_vectors or not right_vectors:
            rows.append({"case_id": case.id, "pair": [left, right], "error": "缺少 chunk 向量"})
            continue
        similarity = multi_chunk_similarity(left_vectors, right_vectors)
        predicted = float(similarity["similarity"]) >= settings.l4_duplicate_threshold
        predictions.append(predicted)
        labels.append(label)
        rows.append(
            {
                "case_id": case.id,
                "pair": [left, right],
                "label": label,
                "similarity": similarity["similarity"],
                "max_chunk_similarity": similarity["max_chunk_similarity"],
                "centroid_similarity": similarity["centroid_similarity"],
                "chunks": [len(left_vectors), len(right_vectors)],
                "predicted": predicted,
                "hit": predicted == label,
            }
        )
        _write_result(
            db,
            case,
            model_version=settings.embedding_model,
            prompt_version=None,
            actual={**similarity, "predicted": predicted, "label": label},
            score=1.0 if predicted == label else 0.0,
        )
    db.commit()
    return {"task": "dedup", "cases": len(rows), "metrics": dedup_metrics(predictions, labels), "rows": rows}


# ------------------------------------------------------------------------ main
def main() -> int:
    args = _args()
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from app.core.config import Settings
    from app.db.session import SessionLocal

    settings = Settings()
    selected = list(TASKS) if args.task == "all" else [args.task]
    summaries: list[dict[str, Any]] = []

    client = None
    if args.judge:
        from app.core.llm import LLMClient

        client = LLMClient(settings)
        if not client.available("medium"):
            print("[warn] LLM_MEDIUM 未配置，--judge 相关任务将跳过", file=sys.stderr)
            args.judge = False

    try:
        with SessionLocal() as db:
            if args.compare:
                from app.services.evaluation import regression_gate

                label_source = resolve_label_source(db, args.label_source)
                report = compare_batches(db, threshold=args.max_regression, label_source=label_source)
                gate = regression_gate(report, threshold=args.max_regression)
                scope = label_source or "all"
                if args.json:
                    print(
                        json.dumps(
                            {"compare": report, "gate": gate, "label_source": scope},
                            ensure_ascii=False,
                            indent=2,
                        )
                    )
                else:
                    print(f"标注来源：{scope}（auto 优先人工金标 human，无金标时用全部用例）")
                    for task_type, item in report.items():
                        if item.get("status") == "insufficient_batches":
                            print(f"[{task_type}] 批次不足，无法对比")
                            continue
                        flag = "⚠️ 回退" if item["regressed"] else "OK"
                        previous_model = item["previous"]["model_version"]
                        latest_model = item["latest"]["model_version"]
                        print(
                            f"[{task_type}] {item['previous']['mean_score']} → {item['latest']['mean_score']}"
                            f"（delta={item['delta']}，{flag}，批次 {previous_model} → {latest_model}）"
                        )
                    if gate["regressed_tasks"]:
                        print(f"门禁失败：回退任务={','.join(gate['regressed_tasks'])}（阈值 {gate['threshold']}）")
                    else:
                        print(
                            f"门禁通过：已对比 {gate['checked_tasks']} 个任务，"
                            f"跳过 {len(gate['skipped_tasks'])} 个（批次不足）"
                        )
                if args.fail_on_regression and gate["failed"]:
                    return 2
                return 0
            if args.seed:
                created = seed(db, max(1, int(args.seed_limit or args.limit)))
                print(
                    "已生成评测用例（label_source=baseline：可做批次回归，不能对外宣称准确率；"
                    "人工复核后用 scripts/eval_labels.py --promote 提升为 human 金标）："
                    + "，".join(f"{task}={count}" for task, count in created.items()),
                )
            runners = {
                "qa": lambda: run_qa(db, settings, args.limit, max(1, min(args.top_k, 20))),
                "summary": lambda: run_summary(db, settings, args.limit, args.judge, client),
                "classification": lambda: run_classification(db, settings, args.limit, args.judge, client),
                "entity_extraction": lambda: run_entities(db, settings, args.limit),
                "dedup": lambda: run_dedup(db, settings, args.limit),
                "importance_rank": lambda: run_importance_rank(db, settings, args.limit, args.judge, client),
            }
            for task in selected:
                summaries.append(runners[task]())
    finally:
        if client is not None:
            client.close()

    if args.json:
        print(json.dumps({"tasks": summaries}, ensure_ascii=False, indent=2))
        return 0
    for summary in summaries:
        if summary.get("skipped"):
            print(f"[{summary['task']}] 跳过：{summary.get('note')}")
            continue
        metrics = summary.get("metrics") or {}
        pretty = "，".join(f"{key}={value}" for key, value in metrics.items())
        print(f"[{summary['task']}] {summary['cases']} 条：{pretty}")
        if summary["task"] == "dedup":
            for row in summary["rows"]:
                print(f"  - case {row['case_id']} pair={row.get('pair')} sim={row.get('similarity')} pred={row.get('predicted')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
