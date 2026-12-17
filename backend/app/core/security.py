"""认证与 RBAC：密码哈希（Argon2id）、JWT 签发/校验与 admin/editor/viewer 依赖。

对应需求：NFR-SEC-01（认证、多用户与角色权限）、FR-API-08（/auth/*、/me）。
设计依据：DEVELOPMENT_PLAN.md §9（邮箱 + 密码 + JWT，不开放自助注册）。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_db

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"
VALID_ROLES = ("admin", "editor", "viewer")

_hasher = PasswordHasher()
bearer_scheme = HTTPBearer(auto_error=False)


class TokenError(ValueError):
    """JWT 无效、过期或类型不匹配。"""


def normalize_login_identifier(identifier: str, settings: Settings) -> str:
    """规范化登录名：去空白转小写；不含 @ 时补全默认邮箱域（admin → admin@ai-radar.local）。"""
    value = identifier.strip().lower()
    if "@" not in value:
        value = f"{value}@{settings.auth_email_domain.strip().lower()}"
    return value


# ---------------------------------------------------------------------------
# 密码哈希
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    """使用 Argon2id 生成密码哈希（仅写入 users.password_hash，不保存明文）。"""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """校验明文密码与哈希；空哈希（如外部 IdP 账号）或格式异常一律视为不匹配。"""
    if not password or not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------
def _create_token(user: User, *, token_type: str, ttl: timedelta, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "jti": uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(user: User, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return _create_token(
        user,
        token_type=ACCESS_TOKEN_TYPE,
        ttl=timedelta(minutes=settings.jwt_access_ttl_minutes),
        settings=settings,
    )


def create_refresh_token(user: User, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return _create_token(
        user,
        token_type=REFRESH_TOKEN_TYPE,
        ttl=timedelta(days=settings.jwt_refresh_ttl_days),
        settings=settings,
    )


def decode_token(token: str, *, expected_type: str, settings: Settings | None = None) -> dict[str, Any]:
    """校验签名、过期时间与 token 类型，返回 payload；失败抛出 TokenError。"""
    settings = settings or get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("token 已过期") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("token 无效") from exc
    if payload.get("type") != expected_type:
        raise TokenError("token 类型不匹配")
    if not payload.get("sub"):
        raise TokenError("token 缺少主体")
    return payload


def user_id_from_token(token: str, *, expected_type: str, settings: Settings | None = None) -> int:
    payload = decode_token(token, expected_type=expected_type, settings=settings)
    try:
        return int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise TokenError("token 主体无效") from exc


# ---------------------------------------------------------------------------
# FastAPI 依赖
# ---------------------------------------------------------------------------
def _unauthorized(detail: str = "未认证或凭证无效") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """解析 Bearer access token 并加载当前用户（每次请求校验 is_active 与最新角色）。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        user_id = user_id_from_token(credentials.credentials, expected_type=ACCESS_TOKEN_TYPE, settings=settings)
    except TokenError as exc:
        raise _unauthorized(str(exc)) from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("账号不存在或已停用")
    return user


def require_roles(*allowed_roles: str):
    """生成角色依赖：先认证，再校验角色，不满足返回 403。"""

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="权限不足")
        return user

    return dependency


# admin：管理信源、评估集、用户与全部操作
require_admin = require_roles("admin")
# editor：创建任务、审核/发布、管理自己的订阅与通知
require_editor = require_roles("admin", "editor")
# viewer：任意已认证角色（查看、检索问答、管理本人订阅与通知）
require_viewer = require_roles(*VALID_ROLES)
