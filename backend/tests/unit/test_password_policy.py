"""默认账号密码策略单测（TD-D26）。"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import verify_password
from app.db.models import User
from app.services.users import (
    DEV_DEFAULT_PASSWORD,
    UserAdminError,
    password_policy_errors,
    seed_default_users,
    upsert_user,
)

USERS_DDL = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    display_name TEXT,
    role TEXT NOT NULL DEFAULT 'viewer',
    password_hash TEXT,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def _settings(**overrides) -> Settings:
    base = {"_env_file": None, "jwt_secret": "unit-test-secret-key-for-ai-radar-auth-32+"}
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as conn:
        conn.exec_driver_sql(USERS_DDL)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session


def test_password_policy_rejects_weak_password():
    settings = _settings(password_min_length=10)
    errors = password_policy_errors("123456", settings=settings)
    assert any("长度" in item for item in errors)
    assert any("数字" in item for item in errors)
    assert password_policy_errors("Str0ng-Passw0rd!", settings=settings) == []


def test_dev_allows_default_weak_password(db):
    settings = _settings()
    results = seed_default_users(db, settings=settings)
    assert [action for _, action in results] == ["created", "created"]
    admin = db.scalar(select(User).where(User.email == "admin@ai-radar.local"))
    assert admin is not None and verify_password(DEV_DEFAULT_PASSWORD, admin.password_hash)


def test_production_refuses_seed_without_explicit_password(db):
    settings = _settings(app_env="production")
    with pytest.raises(UserAdminError):
        seed_default_users(db, settings=settings)


def test_production_refuses_weak_explicit_password(db):
    settings = _settings(app_env="production")
    with pytest.raises(UserAdminError):
        seed_default_users(db, admin_password="123456", user_password="123456", settings=settings)


def test_production_accepts_strong_explicit_passwords(db):
    settings = _settings(app_env="production")
    results = seed_default_users(
        db,
        admin_password="Admin-Str0ng-Pass!",
        user_password="Viewer-Str0ng-Pass!",
        settings=settings,
    )
    assert [action for _, action in results] == ["created", "created"]
    admin = db.scalar(select(User).where(User.email == "admin@ai-radar.local"))
    assert admin is not None and verify_password("Admin-Str0ng-Pass!", admin.password_hash)


def test_production_allows_explicit_weak_override(db):
    settings = _settings(app_env="production")
    user, action = upsert_user(
        db,
        email="ops",
        password="123456",
        role="editor",
        settings=settings,
        allow_weak=True,
    )
    assert action == "created" and user.role == "editor"


def test_production_upsert_rejects_weak_password(db):
    settings = _settings(app_env="production")
    with pytest.raises(UserAdminError):
        upsert_user(db, email="ops", password="password", role="editor", settings=settings)
