"""seed default users: admin / user001 (NFR-SEC-01, FR-API-08, TD-D26)

Revision ID: 0002_seed_default_users
Revises: 0001_baseline
Create Date: 2026-12-17

说明：
- 开发/测试环境（APP_ENV!=production）幂等补充默认账号：
  admin / 123456（role=admin）、user001 / 123456（role=viewer），邮箱域 @ai-radar.local。
- 生产环境（APP_ENV=production）跳过种子，避免创建可猜解口令；请改用：
  `python scripts/seed_users.py --random`（随机强密码）或 `scripts/create_user.py`。
- 密码以 Argon2id 哈希存储；已存在同邮箱账号时不覆盖（ON CONFLICT DO NOTHING）。
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from alembic import op

revision: str = "0002_seed_default_users"
down_revision: str | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADMIN_HASH = "$argon2id$v=19$m=65536,t=3,p=4$l5GX13J62ScFjITQ11vVwg$23HVW/h6HjveOCN/MClDbvOOK0WGJ+rhJjSFDKt36Qc"
USER_HASH = "$argon2id$v=19$m=65536,t=3,p=4$bsa9mHoRSgasIq1tE7LAEw$9b1Z+reznz5KngZXZGf0emEGxuIq0wqAPxH/oFDkj2I"

SEED_SQL = f"""
INSERT INTO users (email, display_name, role, password_hash, is_active) VALUES
    ('admin@ai-radar.local', '管理员', 'admin', '{ADMIN_HASH}', true),
    ('user001@ai-radar.local', '普通用户', 'viewer', '{USER_HASH}', true)
ON CONFLICT (email) DO NOTHING
"""


def upgrade() -> None:
    if (os.getenv("APP_ENV") or "development").strip().lower() == "production":
        print(
            "APP_ENV=production：跳过默认弱密码账号种子；"
            "请运行 `python scripts/seed_users.py --random` 或 `scripts/create_user.py` 初始化账号。"
        )
        return
    op.execute(SEED_SQL)


def downgrade() -> None:
    op.execute(
        f"""
        DELETE FROM users
        WHERE (email = 'admin@ai-radar.local' AND password_hash = '{ADMIN_HASH}')
           OR (email = 'user001@ai-radar.local' AND password_hash = '{USER_HASH}')
        """
    )
