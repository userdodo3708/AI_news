"""评估标注导入/导出与金标提升工具（TD-10）。

背景：`eval_regression.py --seed` 生成的是「现有产出基线」（label_source=baseline），
不能当成对外准确率；只有人工复核后的用例才标记 label_source=human（金标）。
本脚本提供标注工作表导出、回填导入、金标提升与标注统计，供人工标注流程使用。

用法（backend 目录）：
    # 1) 导出待标注工作表（可带模型当前预测，方便人工只改错例）
    python scripts/eval_labels.py --export eval-worksheet.jsonl --task all --with-predictions
    # 2) 人工填写 expected 后回填（默认视为 human 金标）
    python scripts/eval_labels.py --import eval-worksheet.jsonl --labeled-by alice
    # 3) 仅把复核通过的 case 从 baseline 提升为 human
    python scripts/eval_labels.py --promote 12,15,18 --labeled-by alice
    # 4) 查看各任务标注数量
    python scripts/eval_labels.py --summary

JSONL 每行字段：
    {"id": 12, "task_type": "classification", "input_ref": {...}, "expected": {...},
     "label_source": "human", "labeled_by": "alice", "notes": "...", "predicted": {...}}

规则：
- 导入默认 label_source=human；文件内可显式写 baseline/model（不得对外宣称金标）。
- 校验 task_type 与 expected 结构；失败条目输出原因，`--strict` 时以退出码 2 结束。
- 匹配顺序：id（且 task_type/input_ref 一致）→ task_type + 规范化 input_ref。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TASKS = ("summary", "classification", "entity_extraction", "importance_rank", "dedup", "qa")
CATEGORIES = (
    "model", "paper", "tool", "open_source", "funding", "policy", "application", "infra", "research", "other",
)
LABEL_SOURCES = ("human", "baseline", "model")


# ------------------------------------------------------------------ 纯函数（可单测）
def canonical_input_ref(ref: Any) -> str:
    return json.dumps(ref or {}, ensure_ascii=False, sort_keys=True)


def validate_payload(payload: dict[str, Any]) -> list[str]:
    """校验一条标注；返回错误列表（空 = 合法）。"""
    errors: list[str] = []
    task_type = str(payload.get("task_type") or "")
    if task_type not in TASKS:
        errors.append(f"task_type 非法: {task_type!r}")
        return errors
    input_ref = payload.get("input_ref")
    if not isinstance(input_ref, dict) or not input_ref:
        errors.append("input_ref 必须是非空对象")
    expected = payload.get("expected")
    if not isinstance(expected, dict) or not expected:
        errors.append("expected 必须是非空对象")
        return errors
    source = str(payload.get("label_source") or "human")
    if source not in LABEL_SOURCES:
        errors.append(f"label_source 非法: {source!r}")
    if task_type == "classification":
        if str(expected.get("category") or "") not in CATEGORIES:
            errors.append(f"classification.expected.category 必须是 {CATEGORIES} 之一")
    elif task_type == "dedup":
        if not isinstance(expected.get("duplicate"), bool):
            errors.append("dedup.expected.duplicate 必须是布尔值")
    elif task_type == "qa":
        ids = expected.get("article_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(item, int) for item in ids):
            errors.append("qa.expected.article_ids 必须是非空整数数组")
    elif task_type == "entity_extraction":
        names = expected.get("entities")
        if not isinstance(names, list) or not all(isinstance(item, str) and item.strip() for item in names):
            errors.append("entity_extraction.expected.entities 必须是字符串数组")
    elif task_type == "importance_rank":
        ranking = expected.get("ranking")
        if not isinstance(ranking, list) or len(ranking) < 2 or not all(isinstance(item, int) for item in ranking):
            errors.append("importance_rank.expected.ranking 必须是至少 2 个整数的数组")
    elif task_type == "summary":
        points = expected.get("key_points")
        valid = isinstance(points, int) or (
            isinstance(points, list) and all(isinstance(item, dict) and item.get("point") for item in points)
        )
        if not valid:
            errors.append("summary.expected.key_points 必须是整数或 [{point, evidence}] 数组")
    return errors


def payload_from_case(case: Any, prediction: dict[str, Any] | None = None) -> dict[str, Any]:
    row = {
        "id": int(case.id),
        "task_type": case.task_type,
        "input_ref": case.input_ref,
        "expected": case.expected,
        "label_source": case.label_source,
        "labeled_by": case.labeled_by,
        "notes": case.notes,
    }
    if prediction is not None:
        row["predicted"] = prediction.get("actual")
        row["score"] = float(prediction["score"]) if prediction.get("score") is not None else None
    return row


# ------------------------------------------------------------------------ DB
def _latest_predictions(db: Any, case_ids: list[int]) -> dict[int, Any]:
    from sqlalchemy import func, select

    from app.db.models import EvalResult

    if not case_ids:
        return {}
    latest = (
        select(EvalResult.eval_case_id, func.max(EvalResult.id).label("last_id"))
        .where(EvalResult.eval_case_id.in_(case_ids))
        .group_by(EvalResult.eval_case_id)
        .subquery()
    )
    rows = db.execute(select(EvalResult).join(latest, EvalResult.id == latest.c.last_id)).scalars().all()
    return {int(row.eval_case_id): row for row in rows}


def export_cases(db: Any, args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from app.db.models import EvalCase

    stmt = select(EvalCase).order_by(EvalCase.id)
    if args.task != "all":
        stmt = stmt.where(EvalCase.task_type == args.task)
    if args.gold_only:
        stmt = stmt.where(EvalCase.label_source == "human")
    if args.limit:
        stmt = stmt.limit(max(1, int(args.limit)))
    cases = list(db.scalars(stmt).all())
    predictions = _latest_predictions(db, [int(case.id) for case in cases]) if args.with_predictions else {}
    out = Path(args.export)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for case in cases:
            prediction = predictions.get(int(case.id))
            row = payload_from_case(
                case,
                {"actual": prediction.actual, "score": prediction.score} if prediction is not None else None,
            )
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"已导出 {len(cases)} 条标注到 {out}")
    return 0


def import_cases(db: Any, args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from app.db.models import EvalCase

    path = Path(args.import_file)
    if not path.exists():
        print(f"ERROR: 文件不存在: {path}", file=sys.stderr)
        return 2
    updated = created = failed = 0
    errors: list[str] = []
    now = datetime.now(UTC)
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"第 {line_no} 行 JSON 解析失败: {exc}")
            failed += 1
            continue
        problems = validate_payload(payload)
        if problems:
            errors.append(f"第 {line_no} 行校验失败: {'; '.join(problems)}")
            failed += 1
            continue
        task_type = str(payload["task_type"])
        input_ref = payload["input_ref"]
        case = None
        if payload.get("id"):
            candidate = db.get(EvalCase, int(payload["id"]))
            same_input = candidate is not None and canonical_input_ref(candidate.input_ref) == canonical_input_ref(input_ref)
            if candidate is not None and candidate.task_type == task_type and same_input:
                case = candidate
        if case is None:
            case = db.scalar(
                select(EvalCase).where(
                    EvalCase.task_type == task_type,
                    EvalCase.input_ref == input_ref,
                ).limit(1)
            )
        if case is None:
            case = EvalCase(
                task_type=task_type,
                input_ref=input_ref,
                expected=payload["expected"],
                notes=payload.get("notes"),
            )
            db.add(case)
            created += 1
        else:
            case.expected = payload["expected"]
            if payload.get("notes"):
                case.notes = payload["notes"]
            updated += 1
        case.label_source = str(payload.get("label_source") or "human")
        case.labeled_by = str(payload.get("labeled_by") or args.labeled_by or "unknown")
        case.labeled_at = now
    db.commit()
    print(f"导入完成：更新 {updated} 条，新增 {created} 条，失败 {failed} 条")
    for message in errors:
        print(f"  - {message}", file=sys.stderr)
    if errors and args.strict:
        return 2
    return 0


def promote_cases(db: Any, args: argparse.Namespace) -> int:
    from app.db.models import EvalCase

    ids: list[int] = []
    raw = str(args.promote or "").strip()
    if raw and Path(raw).exists():
        raw = Path(raw).read_text(encoding="utf-8")
    for token in raw.replace(";", ",").replace("\n", ",").split(","):
        token = token.strip()
        if token.isdigit():
            ids.append(int(token))
    if not ids:
        print("ERROR: --promote 未提供合法 case id", file=sys.stderr)
        return 2
    now = datetime.now(UTC)
    promoted = 0
    for case_id in ids:
        case = db.get(EvalCase, case_id)
        if case is None:
            print(f"  - case {case_id} 不存在，跳过", file=sys.stderr)
            continue
        if case.label_source == "human":
            continue
        case.label_source = "human"
        case.labeled_by = str(args.labeled_by or "unknown")
        case.labeled_at = now
        promoted += 1
    db.commit()
    print(f"已提升 {promoted} 条为人工金标（label_source=human）")
    return 0


def summarize(db: Any) -> int:
    from sqlalchemy import func, select

    from app.db.models import EvalCase

    rows = db.execute(
        select(EvalCase.task_type, EvalCase.label_source, func.count())
        .group_by(EvalCase.task_type, EvalCase.label_source)
        .order_by(EvalCase.task_type, EvalCase.label_source)
    ).all()
    if not rows:
        print("eval_cases 为空：先运行 scripts/eval_regression.py --seed 生成基线用例")
        return 0
    totals: dict[str, int] = {}
    print(f"{'task':<20}{'label_source':<14}count")
    for task_type, label_source, count in rows:
        print(f"{task_type:<20}{label_source:<14}{count}")
        totals[label_source] = totals.get(label_source, 0) + int(count)
    human = totals.get("human", 0)
    print(f"\n合计：{sum(totals.values())} 条；人工金标 {human} 条")
    if human == 0:
        print("提示：当前没有人工金标，回归结果只能用于批次对比，不能对外宣称准确率（TD-10）")
    return 0


# ------------------------------------------------------------------------ main
def main() -> int:
    parser = argparse.ArgumentParser(description="AI Radar 评估标注导入/导出（TD-10）")
    parser.add_argument("--export", default="", help="导出 JSONL 路径（标注工作表）")
    parser.add_argument("--import", dest="import_file", default="", help="导入 JSONL 路径")
    parser.add_argument("--promote", default="", help="把 case id 提升为人工金标（逗号分隔或文件路径）")
    parser.add_argument("--summary", action="store_true", help="按任务/标注来源统计数量")
    parser.add_argument("--task", choices=(*TASKS, "all"), default="all", help="导出时限制任务类型")
    parser.add_argument("--gold-only", action="store_true", help="只导出人工金标")
    parser.add_argument("--with-predictions", action="store_true", help="导出时附带最近一次评测预测")
    parser.add_argument("--limit", type=int, default=0, help="导出条数上限（0=不限）")
    parser.add_argument("--labeled-by", default="", help="标注人（写入 labeled_by）")
    parser.add_argument("--strict", action="store_true", help="导入存在失败条目时以退出码 2 结束")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    args = parser.parse_args()

    if args.database_url:
        import os

        os.environ["DATABASE_URL"] = args.database_url

    actions = [bool(args.export), bool(args.import_file), bool(args.promote), bool(args.summary)]
    if sum(actions) != 1:
        print("ERROR: 需要且只能指定 --export / --import / --promote / --summary 之一", file=sys.stderr)
        return 2

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        if args.export:
            return export_cases(db, args)
        if args.import_file:
            return import_cases(db, args)
        if args.promote:
            return promote_cases(db, args)
        return summarize(db)


if __name__ == "__main__":
    raise SystemExit(main())
