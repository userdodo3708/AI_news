"""上线前安全配置检查（NFR-SEC-02 / TD-D12 / TD-D26）。

检查项：
- 生产环境 JWT 密钥、CORS、数据库密码、Webhook 签名、对象存储密钥、初始账号密码策略；
- 可选连接数据库，检查默认账号（admin/user001）是否仍使用开发弱密码 123456。

用法（在 backend 目录）：
    python scripts/security_check.py
    python scripts/security_check.py --database-url postgresql+psycopg://airadar@localhost:5432/airadar
    python scripts/security_check.py --json

退出码：0 通过（允许仅有 warning）；1 存在 error；2 连接数据库失败。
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


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Radar 上线前安全配置检查")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL；提供时检查默认账号密码")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    args = parser.parse_args()

    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from app.core.config import get_settings
    from app.core.security_checks import evaluate_default_accounts, evaluate_settings, has_errors

    settings = get_settings()
    issues = evaluate_settings(settings)

    if args.database_url:
        from sqlalchemy.exc import SQLAlchemyError

        from app.db.session import SessionLocal

        try:
            with SessionLocal() as db:
                issues.extend(evaluate_default_accounts(db, settings))
                db.rollback()
        except SQLAlchemyError as exc:
            print(f"ERROR: 连接数据库失败: {exc}", file=sys.stderr)
            return 2

    failed = has_errors(issues)
    if args.json:
        print(
            json.dumps(
                {
                    "app_env": settings.app_env,
                    "passed": not failed,
                    "issues": [issue.as_dict() for issue in issues],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"APP_ENV={settings.app_env}")
        if issues:
            for issue in issues:
                marker = "ERROR" if issue.severity == "error" else "WARN"
                print(f"[{marker}] {issue.code}: {issue.message}")
        else:
            print("未发现安全问题")
        print("结论：" + ("通过" if not failed else "不通过（生产环境禁止启动）"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
