"""用户账号管理：创建/更新本地账号与初始化默认账户（DEVELOPMENT_PLAN §9 / §14.3）。

不开放自助注册：账号由管理员通过脚本 `scripts/create_user.py` / `scripts/seed_users.py` 创建。
密码仅以 Argon2id 哈希写入 `users.password_hash`。

安全约束（TD-D26）：
- 开发/测试环境允许默认弱密码 `123456`，便于本地验收；
- `APP_ENV=production` 时必须显式提供强密码（参数或 `BOOTSTRAP_*_PASSWORD`），否则拒绝创建默认账号；
- 生产环境拒绝常见弱密码、纯数字与长度不足的密码（可用 `allow_weak=True` 临时覆盖，仅限明确授权场景）。
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import VALID_ROLES, hash_password, normalize_login_identifier, verify_password
from app.db.models import User

DEV_DEFAULT_PASSWORD = "123456"

# 默认初始化账号（开发/验收用；生产环境必须显式提供强密码）
DEFAULT_USERS: tuple[dict[str, str], ...] = (
    {"email": "admin@ai-radar.local", "role": "admin", "display_name": "管理员"},
    {"email": "user001@ai-radar.local", "role": "viewer", "display_name": "普通用户"},
)

COMMON_WEAK_PASSWORDS = frozenset(
    {
        "123456",
        "12345678",
        "123456789",
        "111111",
        "000000",
        "888888",
        "password",
        "passw0rd",
        "admin",
        "admin123",
        "qwerty",
        "abc123",
        "letmein",
    }
)


class UserAdminError(ValueError):
    """用户创建/更新参数不合法。"""


def password_policy_errors(password: str, *, settings: Settings) -> list[str]:
    """返回密码不满足策略的原因列表（空列表表示通过）。"""
    errors: list[str] = []
    min_length = max(1, int(settings.password_min_length or 10))
    if len(password or "") < min_length:
        errors.append(f"密码长度至少 {min_length} 位")
    if (password or "").strip().lower() in COMMON_WEAK_PASSWORDS:
        errors.append("密码属于常见弱密码")
    if (password or "").isdigit():
        errors.append("密码不能全部为数字")
    return errors


def ensure_password_allowed(password: str, *, settings: Settings, allow_weak: bool = False) -> None:
    """生产环境密码策略校验；开发/测试环境不强制，`allow_weak` 可显式跳过。"""
    if allow_weak or settings.app_env != "production":
        return
    errors = password_policy_errors(password, settings=settings)
    if errors:
        raise UserAdminError(
            "；".join(errors) + "（APP_ENV=production；如确需临时弱密码请由管理员显式使用 --allow-weak）"
        )


def is_dev_default_password(password_hash: str | None) -> bool:
    """判断哈希是否对应开发默认密码（用于上线前安全检查）。"""
    return verify_password(DEV_DEFAULT_PASSWORD, password_hash)


def upsert_user(
    db: Session,
    *,
    email: str,
    password: str,
    role: str = "viewer",
    display_name: str | None = None,
    update_existing: bool = False,
    settings: Settings | None = None,
    allow_weak: bool = False,
) -> tuple[User, str]:
    """创建用户；已存在时默认跳过，`update_existing=True` 则更新密码/角色/显示名。

    返回 (user, action)，action ∈ {"created", "updated", "skipped"}。
    """
    settings = settings or get_settings()
    if role not in VALID_ROLES:
        raise UserAdminError(f"role 必须是 {'/'.join(VALID_ROLES)}")
    if not password:
        raise UserAdminError("密码不能为空")
    ensure_password_allowed(password, settings=settings, allow_weak=allow_weak)
    normalized_email = normalize_login_identifier(email, settings)
    if not normalized_email or normalized_email.startswith("@"):
        raise UserAdminError("邮箱不能为空")

    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if user is not None:
        if not update_existing:
            return user, "skipped"
        user.password_hash = hash_password(password)
        user.role = role
        if display_name is not None:
            user.display_name = display_name
        user.is_active = True
        db.commit()
        db.refresh(user)
        return user, "updated"

    user = User(
        email=normalized_email,
        display_name=display_name,
        role=role,
        password_hash=hash_password(password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, "created"


def seed_default_users(
    db: Session,
    *,
    update_existing: bool = False,
    admin_password: str | None = None,
    user_password: str | None = None,
    allow_weak: bool = False,
    settings: Settings | None = None,
) -> list[tuple[str, str]]:
    """幂等创建默认账号 admin / user001，返回 [(email, action), ...]。

    - 开发/测试：未提供密码时使用 `123456`；
    - 生产：必须提供 `admin_password`/`user_password`（或配置 `BOOTSTRAP_*_PASSWORD`），否则抛 `UserAdminError`，
      避免在生产环境静默创建弱密码账号。
    """
    settings = settings or get_settings()
    admin_password = admin_password or settings.bootstrap_admin_password or ""
    user_password = user_password or settings.bootstrap_user_password or ""
    if settings.app_env == "production":
        missing = [
            label
            for label, value in (("admin", admin_password), ("user001", user_password))
            if not value
        ]
        if missing:
            raise UserAdminError(
                "生产环境不创建弱密码默认账号：请显式提供强密码（--admin-password/--user-password）"
                "或使用 --random 生成随机密码；缺失账号：" + "、".join(missing)
            )
    else:
        admin_password = admin_password or DEV_DEFAULT_PASSWORD
        user_password = user_password or DEV_DEFAULT_PASSWORD

    results: list[tuple[str, str]] = []
    for item, password in zip(DEFAULT_USERS, (admin_password, user_password), strict=True):
        user, action = upsert_user(
            db,
            email=item["email"],
            password=password,
            role=item["role"],
            display_name=item.get("display_name"),
            update_existing=update_existing,
            settings=settings,
            allow_weak=allow_weak,
        )
        results.append((user.email, action))
    return results
