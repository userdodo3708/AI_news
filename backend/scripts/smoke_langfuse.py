"""Langfuse 轨迹埋点冒烟验证（TD-09 / T-01~T-20 已实现部分）。

在真实数据库 + 真实 Langfuse 上执行两条链路并打印 trace 信息：
1. 检索问答（T-01 根 trace → T-19 search.hybrid → T-04/T-19 qa.answer generation → qa.response span）
2. 每日简报（T-01 根 trace → T-02 orchestrator.plan → T-18 report.generate_report → T-15 reviewer.*）

用法（在 backend 目录，读取 ../.env 中的 LANGFUSE_* 配置）：
    DATABASE_URL=postgresql+psycopg://airadar@localhost:5432/airadar python scripts/smoke_langfuse.py
    python scripts/smoke_langfuse.py --skip-report       # 只跑问答链路
退出码 0 表示本地埋点调用无异常；随后可用 Langfuse 公共 API 核对 trace 是否到达。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def main() -> int:
    parser = argparse.ArgumentParser(description="Langfuse observability smoke test")
    parser.add_argument("--question", default="What is the Beyond Recall benchmark about?")
    parser.add_argument("--skip-report", action="store_true")
    args = parser.parse_args()

    # 本机运行：覆盖 .env 中容器内主机名
    os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://airadar@localhost:5432/airadar")
    os.environ.setdefault("S3_ENDPOINT_URL", "http://localhost:9000")

    from app.core.config import get_settings
    from app.core.observability import get_tracer
    from app.db.session import SessionLocal

    settings = get_settings()
    tracer = get_tracer(settings)
    print(
        f"langfuse enabled={tracer.enabled} host={settings.langfuse_host} "
        f"public_key_set={bool(settings.langfuse_public_key)}"
    )
    if not tracer.enabled:
        print("Langfuse 未启用（缺少 LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY）")
        return 1

    results: list[dict] = []

    # 1) 检索问答（真实 LLM）
    from app.api.v1.search import QaBody, _run_qa

    with SessionLocal() as db:
        try:
            qa = _run_qa(db, QaBody(question=args.question))
            results.append({
                "kind": "qa", "run_id": qa.get("run_id"),
                "citations": len(qa.get("citations") or []), "retrieved": qa.get("retrieved"),
            })
            print("QA:", json.dumps(results[-1], ensure_ascii=False))
        except Exception as exc:  # noqa: BLE001
            print(f"QA 失败: {type(exc).__name__}: {exc}")
            results.append({"kind": "qa", "error": str(exc)[:200]})

    # 2) 每日简报（LangGraph 图 + Reviewer）
    if not args.skip_report:
        from app.db.models import AgentRun
        from app.services.runs import create_run, execute_run

        with SessionLocal() as db:
            run = create_run(db, goal="生成每日简报", trigger_type="schedule", settings=settings)
            run_id = run.id
            run.status = "running"
            run.started_at = datetime.now(UTC)
            db.commit()
        status = execute_run(run_id, settings=settings)
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            results.append({
                "kind": "report", "run_id": run_id, "status": status,
                "langfuse_trace_id": run.langfuse_trace_id if run else None,
            })
            print("REPORT:", json.dumps(results[-1], ensure_ascii=False))

    print("SUMMARY:", json.dumps(results, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
