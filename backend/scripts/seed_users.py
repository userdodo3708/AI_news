"""幂等写入默认账号（NFR-SEC-01 / FR-API-08 / TD-D26）。

默认账号：
- admin   （role=admin）  —— admin@ai-radar.local
- user001 （role=viewer） —— user001@ai-radar.local

密码策略（TD-D26）：
- 开发/测试（APP_ENV!=production）：未指定密码时使用 123456，便于本地验收；
- 生产（APP_ENV=production）：不创建弱密码账号，必须显式提供强密码或使用 `--random` 随机生成；
  随机密码只打印一次，请立即保存到密码管理器。

用法（在 backend 目录）：
    python scripts/seed_users.py                              # 开发：admin/user001 + 123456
    python scripts/seed_users.py --random                     # 随机强密码（推荐生产）
    python scripts/seed_users.py --admin-password '<强密码>' --user-password '<强密码>'
    python scripts/seed_users.py --update-existing            # 已存在时重置密码/角色
    python scripts/seed_users.py --database-url postgresql+psycopg://airadar@localhost:5432/airadar
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _random_password() -> str:
    return secrets.token_urlsafe(18)


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed default AI Radar users (admin / user001)")
    parser.add_argument("--update-existing", action="store_true", help="已存在时重置密码/角色")
    parser.add_argument("--admin-password", default=None, help="admin 账号密码（生产必须为强密码）")
    parser.add_argument("--user-password", default=None, help="user001 账号密码（生产必须为强密码）")
    parser.add_argument("--random", action="store_true", help="为缺省账号生成随机强密码并打印一次")
    parser.add_argument("--allow-weak", action="store_true", help="允许生产环境使用弱密码（仅限明确授权场景）")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    args = parser.parse_args()

    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from sqlalchemy.exc import SQLAlchemyError

    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.services.users import UserAdminError, seed_default_users

    settings = get_settings()
    generated: list[str] = []
    admin_password = args.admin_password
    user_password = args.user_password
    if args.random or (settings.app_env == "production" and not (admin_password or user_password)):
        if not admin_password:
            admin_password = _random_password()
            generated.append(f"admin {admin_password}")
        if not user_password:
            user_password = _random_password()
            generated.append(f"user001 {user_password}")

    try:
        with SessionLocal() as db:
            results = seed_default_users(
                db,
                update_existing=args.update_existing,
                admin_password=admin_password,
                user_password=user_password,
                allow_weak=args.allow_weak,
                settings=settings,
            )
    except UserAdminError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(f"ERROR: 写入数据库失败: {exc}", file=sys.stderr)
        return 1

    for email, action in results:
        print(f"{action}: {email}")
    if generated:
        print("已生成随机密码（仅显示一次，请立即保存）：")
        for item in generated:
            print(f"  {item}")
    elif settings.app_env != "production":
        print("开发环境默认密码：admin / 123456、user001 / 123456（生产环境请使用 --random 或显式强密码）。")
    else:
        print("生产环境账号已按显式提供的强密码创建（密码不打印）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
