"""初始化数据库：对目标库执行项目根目录的 schema.sql。

用法：
    python scripts/init_db.py [--database-url postgresql://...] [--schema ../schema.sql]

说明：schema.sql 不是幂等脚本，本命令只用于空库初始化；重复执行会因对象已存在而失败，
这是预期行为（后续结构迁移请使用 Alembic）。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMA = ROOT / "schema.sql"


def _to_psycopg_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize AI Radar database from schema.sql")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""))
    parser.add_argument("--schema", default=str(DEFAULT_SCHEMA))
    args = parser.parse_args()

    if not args.database_url:
        print("ERROR: DATABASE_URL 未设置，且未通过 --database-url 指定", file=sys.stderr)
        return 2

    schema_path = Path(args.schema)
    if not schema_path.exists():
        print(f"ERROR: schema 文件不存在: {schema_path}", file=sys.stderr)
        return 2

    try:
        import psycopg
    except ImportError:
        print("ERROR: 需要安装 psycopg：pip install 'psycopg[binary]'", file=sys.stderr)
        return 2

    sql = schema_path.read_text(encoding="utf-8")
    dsn = _to_psycopg_dsn(args.database_url)
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql)  # psycopg3 简单查询协议支持一次执行多条语句
    print(f"OK: 已执行 {schema_path.name} 到目标数据库")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
