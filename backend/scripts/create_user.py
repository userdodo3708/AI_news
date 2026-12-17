"""创建/更新本地用户账号（不开放自助注册；DEVELOPMENT_PLAN §9 / §14.3）。

用法（在 backend 目录）：
    python scripts/create_user.py --email ops@ai-radar.local --password '<强密码>' --role editor
    python scripts/create_user.py --email admin --random --role admin --update-existing
    python scripts/create_user.py --init-defaults            # 开发：admin / user001（密码 123456）
    python scripts/create_user.py --init-defaults --random   # 随机强密码（生产推荐）

说明：
- email 可传完整邮箱或裸账户名（自动补全 @AUTH_EMAIL_DOMAIN，默认 ai-radar.local）
- 密码使用 Argon2id 哈希后写入 users.password_hash，不打印、不落明文（--random 生成时仅显示一次）
- APP_ENV=production 时拒绝常见弱密码与短密码（可用 --allow-weak 显式覆盖，仅限授权场景）
- 本机运行连接 Docker 中的 PostgreSQL 时加 `--database-url postgresql+psycopg://airadar@localhost:5432/airadar`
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Create/update an AI Radar user account")
    parser.add_argument("--email", help="完整邮箱或账户名（如 admin）")
    parser.add_argument("--password", help="明文密码（脚本内 Argon2id 哈希后写入）")
    parser.add_argument("--random", action="store_true", help="未提供 --password 时生成随机强密码并打印一次")
    parser.add_argument("--role", choices=("admin", "editor", "viewer"), default="viewer")
    parser.add_argument("--display-name", default=None)
    parser.add_argument("--update-existing", action="store_true", help="账号已存在时更新密码/角色/显示名")
    parser.add_argument("--init-defaults", action="store_true", help="创建默认账号 admin / user001")
    parser.add_argument("--allow-weak", action="store_true", help="允许生产环境使用弱密码（仅限明确授权场景）")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    args = parser.parse_args()

    if args.init_defaults and (args.email or args.password):
        parser.error("--init-defaults 不能与 --email/--password 同时使用")
    if not args.init_defaults and (not args.email or not (args.password or args.random)):
        parser.error("需要 --email 与 --password（或 --random），或使用 --init-defaults")

    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    from sqlalchemy.exc import SQLAlchemyError

    from app.db.session import SessionLocal
    from app.services.users import UserAdminError, seed_default_users, upsert_user

    generated_password: str | None = None
    password = args.password
    if not args.init_defaults and not password:
        generated_password = secrets.token_urlsafe(18)
        password = generated_password

    try:
        with SessionLocal() as db:
            if args.init_defaults:
                results = seed_default_users(
                    db,
                    update_existing=args.update_existing,
                    allow_weak=args.allow_weak,
                )
                for email, action in results:
                    print(f"{action}: {email}")
                return 0
            user, action = upsert_user(
                db,
                email=args.email,
                password=password or "",
                role=args.role,
                display_name=args.display_name,
                update_existing=args.update_existing,
                allow_weak=args.allow_weak,
            )
            print(f"{action}: {user.email} role={user.role}")
            if generated_password:
                print(f"已生成随机密码（仅显示一次，请立即保存）：{generated_password}")
            return 0
    except UserAdminError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(f"ERROR: 写入数据库失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
