"""性能统计脚本（NFR-PERF-01 / DEVELOPMENT_PLAN §12.3）。

统计「采集→可检索」端到端延迟并输出 P50/P95/P99，对照目标 P95 ≤ 15 分钟给出结论。
口径见 `app/services/perf.py`：
- 每篇文章：`articles.analyzed_at − raw_documents.fetched_at`
  （仅 `status IN ('analyzed','reviewed')` 且 `duplicate_of IS NULL`）
- 附带 Agent 运行耗时（`agent_runs.finished_at − started_at`，`status='succeeded'`）

用法（backend 目录）：
    .venv/Scripts/python.exe scripts/perf_report.py \
        --database-url postgresql+psycopg://airadar@localhost:5432/airadar
    .venv/Scripts/python.exe scripts/perf_report.py --days 7 --json
    .venv/Scripts/python.exe scripts/perf_report.py --since 2026-12-14 --until 2026-12-16 --min-samples 30

说明：样本数低于 `--min-samples` 时只输出观测值并标注「样本不足」，不下达标结论；
定时流水线持续运行后再按周/月读取，必要时配合压测样本。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.perf import (  # noqa: E402
    EndToEndSample,
    RunSample,
    build_report,
    format_report_text,
)


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"日期格式应为 YYYY-MM-DD：{value}") from exc


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="统计流水线端到端延迟 P50/P95/P99（NFR-PERF-01）")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    parser.add_argument("--days", type=int, default=30, help="统计最近 N 天（按 analyzed_at，0=不限；默认 30）")
    parser.add_argument("--since", type=_parse_date, default=None, help="起始日期 YYYY-MM-DD（按本地时区，含当天）")
    parser.add_argument("--until", type=_parse_date, default=None, help="结束日期 YYYY-MM-DD（按本地时区，含当天）")
    parser.add_argument("--target-minutes", type=float, default=15.0, help="P95 目标阈值（分钟，默认 15）")
    parser.add_argument("--min-samples", type=int, default=100, help="样本充足门槛（默认 100，低于则只输出观测值）")
    parser.add_argument("--slowest", type=int, default=5, help="输出最慢文章条数（默认 5，0=不输出）")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    return parser.parse_args()


def _scope_label(args: argparse.Namespace) -> str:
    parts = []
    if args.since or args.until:
        parts.append(f"{args.since.isoformat() if args.since else '最早'} ~ {args.until.isoformat() if args.until else '最新'}")
    elif args.days > 0:
        parts.append(f"最近 {args.days} 天")
    else:
        parts.append("全部时间")
    return "，".join(parts)


def _axis_bounds(args: argparse.Namespace, tz: tzinfo) -> tuple[datetime | None, datetime | None]:
    """返回 (since_dt, until_dt)；未指定时为 None。按本地时区自然日。"""
    since_dt = datetime.combine(args.since, time.min, tzinfo=tz) if args.since else None
    until_dt = datetime.combine(args.until + timedelta(days=1), time.min, tzinfo=tz) if args.until else None
    return since_dt, until_dt


def collect_samples(db: Any) -> tuple[list[EndToEndSample], list[RunSample]]:
    """从数据库读取端到端样本与 Agent 运行样本。"""
    from sqlalchemy import select

    from app.db.models import AgentRun, Article, RawDocument

    rows = db.execute(
        select(Article.id, RawDocument.fetched_at, Article.analyzed_at)
        .join(RawDocument, RawDocument.id == Article.raw_document_id)
        .where(
            Article.analyzed_at.is_not(None),
            Article.duplicate_of.is_(None),
            Article.status.in_(("analyzed", "reviewed")),
        )
        .order_by(Article.id)
    ).all()
    e2e = [EndToEndSample(article_id=int(row[0]), fetched_at=row[1], analyzed_at=row[2]) for row in rows]
    run_rows = db.execute(
        select(AgentRun.id, AgentRun.started_at, AgentRun.finished_at).where(
            AgentRun.status == "succeeded",
            AgentRun.started_at.is_not(None),
            AgentRun.finished_at.is_not(None),
        )
    ).all()
    runs = [RunSample(run_id=int(row[0]), started_at=row[1], finished_at=row[2]) for row in run_rows]
    return e2e, runs


def main() -> int:
    args = _args()
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from zoneinfo import ZoneInfo

    from app.core.config import Settings
    from app.db.session import SessionLocal

    settings = Settings()
    tz = ZoneInfo(settings.app_timezone)
    cutoff = (
        datetime.now(UTC) - timedelta(days=args.days)
        if args.days > 0 and not (args.since or args.until)
        else None
    )
    since_dt, until_dt = _axis_bounds(args, tz)

    with SessionLocal() as db:
        e2e_all, runs_all = collect_samples(db)

    def _visible(dt: datetime) -> bool:
        aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
        if since_dt is not None or until_dt is not None:
            return (since_dt is None or aware >= since_dt) and (until_dt is None or aware < until_dt)
        if cutoff is not None:
            return aware >= cutoff
        return True

    e2e = [sample for sample in e2e_all if _visible(sample.analyzed_at)]
    runs = [sample for sample in runs_all if _visible(sample.finished_at)]

    report: dict[str, Any] = build_report(
        e2e,
        runs,
        tz_name=settings.app_timezone,
        target_minutes=args.target_minutes,
        min_samples=args.min_samples,
        slowest=args.slowest,
    )
    report["scope"] = _scope_label(args)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report_text(report, scope_label=report["scope"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
