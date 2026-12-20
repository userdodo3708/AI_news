"""按保留期清理内部对象存储快照（TD-D11）。

用法（backend 目录）：
    # 预演：只列出超期候选，不删除
    .venv/Scripts/python.exe scripts/cleanup_snapshots.py --dry-run
    # 执行清理
    .venv/Scripts/python.exe scripts/cleanup_snapshots.py --limit 500
    # 临时覆盖保留天数（默认取 S3_SNAPSHOT_RETENTION_DAYS）
    .venv/Scripts/python.exe scripts/cleanup_snapshots.py --retention-days 30 --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="按保留期清理内部对象存储快照（raw_documents.snapshot_path）")
    parser.add_argument("--dry-run", action="store_true", help="只列出超期候选，不删除对象、不写库")
    parser.add_argument("--limit", type=int, default=500, help="单次最多处理的文档数（默认 500，上限 5000）")
    parser.add_argument("--retention-days", type=int, default=0, help="覆盖 S3_SNAPSHOT_RETENTION_DAYS（>0 生效）")
    parser.add_argument("--database-url", default="", help="覆盖 DATABASE_URL")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    return parser.parse_args()


def main() -> int:
    args = _args()
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url
    if args.retention_days and args.retention_days > 0:
        os.environ["S3_SNAPSHOT_RETENTION_DAYS"] = str(args.retention_days)

    from app.core.config import Settings
    from app.db.session import SessionLocal
    from app.services.maintenance import cleanup_snapshots

    settings = Settings()
    with SessionLocal() as db:
        result = cleanup_snapshots(db, settings, dry_run=args.dry_run, limit=args.limit)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"保留期 {result['retention_days']} 天（截止 {result['cutoff']}）"
            f"{' [dry-run]' if result['dry_run'] else ''}："
            f"候选 {result['candidates']} / 已删除 {result['deleted']} / 失败 {result['failed']}"
        )
        for item in result["items"]:
            print(f"  - doc {item['raw_document_id']}: {item['snapshot_path']}")
        for failure in result["failures"]:
            print(f"  ! doc {failure['raw_document_id']}: {failure['error']}")
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
