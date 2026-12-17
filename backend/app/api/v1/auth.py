"""认证接口：/auth/login、/auth/refresh、/me（DEVELOPMENT_PLAN §7.7 / §9，FR-API-08）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    REFRESH_TOKEN_TYPE,
    TokenError,
    bearer_scheme,
    create_access_token,
    create_refresh_token,
    get_current_user,
    normalize_login_identifier,
    user_id_from_token,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    """登录请求：邮箱（或省略域名的账户名）+ 密码。"""

    email: str | None = Field(default=None, max_length=320)
    username: str | None = Field(default=None, max_length=320)
    identifier: str | None = Field(default=None, max_length=320)
    password: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def _require_identifier(self) -> LoginRequest:
        if not (self.email or self.username or self.identifier):
            raise ValueError("需要提供 email（或 username）")
        return self

    @property
    def login_identifier(self) -> str:
        return (self.email or self.username or self.identifier or "").strip()


class RefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=4096)


def user_to_dict(user: User) -> dict[str, Any]:
    created = user.created_at
    return {
        "id": int(user.id),
        "username": user.email.split("@", 1)[0],
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "is_active": bool(user.is_active),
        "created_at": created.isoformat() if isinstance(created, datetime) else None,
    }


def _token_response(user: User, settings: Settings) -> dict[str, Any]:
    return {
        "access_token": create_access_token(user, settings),
        "refresh_token": create_refresh_token(user, settings),
        "token_type": "bearer",
        "expires_in": settings.jwt_access_ttl_minutes * 60,
        "refresh_expires_in": settings.jwt_refresh_ttl_days * 86400,
        "user": user_to_dict(user),
    }


def _auth_error(detail: str, status_code: int = status.HTTP_401_UNAUTHORIZED) -> HTTPException:
    return HTTPException(status_code=status_code, detail=detail, headers={"WWW-Authenticate": "Bearer"})


@router.post("/login")
def login(
    body: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """邮箱/账户名 + 密码登录，签发 access（默认 30 分钟）与 refresh（默认 7 天）token。"""
    email = normalize_login_identifier(body.login_identifier, settings)
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise _auth_error("邮箱或密码错误")
    if not user.is_active:
        raise _auth_error("账号已停用", status.HTTP_403_FORBIDDEN)
    return _token_response(user, settings)


@router.post("/refresh")
def refresh(
    body: RefreshRequest | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """用 refresh token 换取新的 access/refresh token（refresh token 轮换）。"""
    token = (body.refresh_token if body and body.refresh_token else None) or (
        credentials.credentials if credentials is not None and credentials.scheme.lower() == "bearer" else None
    )
    if not token:
        raise _auth_error("缺少 refresh_token")
    try:
        user_id = user_id_from_token(token, expected_type=REFRESH_TOKEN_TYPE, settings=settings)
    except TokenError as exc:
        raise _auth_error(str(exc)) from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _auth_error("账号不存在或已停用")
    return _token_response(user, settings)


@me_router.get("/me")
def me(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """返回当前登录用户信息与角色。"""
    return user_to_dict(current_user)
