"""认证与 RBAC 单测：Argon2 密码哈希、JWT 签发/校验、/auth/* 与 /me、角色依赖与接口保护（NFR-SEC-01、FR-API-08）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.subscriptions import _check_owner
from app.core.config import Settings, get_settings
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    require_admin,
    require_editor,
    require_viewer,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db
from app.main import create_app
from app.services.users import DEFAULT_USERS, UserAdminError, seed_default_users, upsert_user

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
    base = {
        "_env_file": None,
        "jwt_secret": "unit-test-secret-key-for-ai-radar-auth-32+",
        "jwt_algorithm": "HS256",
        "jwt_access_ttl_minutes": 30,
        "jwt_refresh_ttl_days": 7,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def auth_env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as conn:
        conn.exec_driver_sql(USERS_DDL)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with session_factory() as db:
        results = seed_default_users(db)
        assert [action for _, action in results] == ["created", "created"]
        editor = User(
            email="editor@ai-radar.local",
            display_name="编辑",
            role="editor",
            password_hash=hash_password("editor-pass"),
            is_active=True,
        )
        disabled = User(
            email="disabled@ai-radar.local",
            display_name="停用账号",
            role="editor",
            password_hash=hash_password("123456"),
            is_active=False,
        )
        db.add_all([editor, disabled])
        db.commit()

    settings = _settings()

    def override_db():
        with session_factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)
    yield SimpleNamespace(
        client=client, settings=settings, session_factory=session_factory, app=app
    )
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 密码哈希与 JWT
# ---------------------------------------------------------------------------
def test_password_hash_uses_argon2id_and_verifies():
    hashed = hash_password("123456")
    assert hashed.startswith("$argon2id$")
    assert "123456" not in hashed
    assert verify_password("123456", hashed) is True
    assert verify_password("wrong", hashed) is False
    assert hash_password("123456") != hashed  # 每次哈希使用独立随机盐


@pytest.mark.parametrize("password_hash", [None, "", "not-a-hash", "$argon2id$broken"])
def test_verify_password_handles_missing_or_invalid_hash(password_hash):
    assert verify_password("123456", password_hash) is False
    assert verify_password("", password_hash) is False


def test_seed_default_users_match_required_accounts():
    # 密码不再固化在 DEFAULT_USERS（TD-D26）：开发默认 123456，生产必须显式提供强密码
    assert [(u["email"], u["role"]) for u in DEFAULT_USERS] == [
        ("admin@ai-radar.local", "admin"),
        ("user001@ai-radar.local", "viewer"),
    ]


def test_jwt_access_and_refresh_tokens_have_type_and_claims():
    settings = _settings()
    user = SimpleNamespace(id=7, email="admin@ai-radar.local", role="admin")
    access = create_access_token(user, settings)
    refresh = create_refresh_token(user, settings)

    access_payload = decode_token(access, expected_type="access", settings=settings)
    assert access_payload["sub"] == "7"
    assert access_payload["role"] == "admin"
    assert access_payload["exp"] > access_payload["iat"]

    with pytest.raises(TokenError):
        decode_token(access, expected_type="refresh", settings=settings)
    with pytest.raises(TokenError):
        decode_token(refresh, expected_type="access", settings=settings)
    assert decode_token(refresh, expected_type="refresh", settings=settings)["sub"] == "7"


def test_jwt_rejects_expired_wrong_secret_and_garbage():
    settings = _settings()
    user = SimpleNamespace(id=7, email="admin@ai-radar.local", role="admin")
    access = create_access_token(user, settings)

    with pytest.raises(TokenError):
        decode_token(access, expected_type="access", settings=_settings(jwt_secret="another-secret-key-32-bytes-long!!"))
    with pytest.raises(TokenError):
        decode_token("not-a-jwt", expected_type="access", settings=settings)

    expired = jwt.encode(
        {
            "sub": "7",
            "type": "access",
            "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenError):
        decode_token(expired, expected_type="access", settings=settings)


# ---------------------------------------------------------------------------
# /auth/login、/auth/refresh、/me
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("payload", "expected_email"),
    [
        ({"email": "admin", "password": "123456"}, "admin@ai-radar.local"),
        ({"email": "admin@ai-radar.local", "password": "123456"}, "admin@ai-radar.local"),
        ({"username": "user001", "password": "123456"}, "user001@ai-radar.local"),
        ({"identifier": "user001@ai-radar.local", "password": "123456"}, "user001@ai-radar.local"),
    ],
)
def test_login_accepts_bare_or_full_email(auth_env, payload, expected_email):
    resp = auth_env.client.post("/api/v1/auth/login", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60
    assert body["refresh_expires_in"] == 7 * 86400
    assert body["user"]["email"] == expected_email
    assert body["user"]["role"] == ("admin" if expected_email.startswith("admin") else "viewer")
    assert "password_hash" not in body["user"]
    access_payload = decode_token(body["access_token"], expected_type="access", settings=auth_env.settings)
    assert access_payload["email"] == expected_email


def test_login_rejects_wrong_password_unknown_user_and_inactive(auth_env):
    wrong = auth_env.client.post("/api/v1/auth/login", json={"email": "admin", "password": "bad"})
    assert wrong.status_code == 401
    assert wrong.headers.get("www-authenticate") == "Bearer"

    unknown = auth_env.client.post("/api/v1/auth/login", json={"email": "nobody", "password": "123456"})
    assert unknown.status_code == 401

    disabled = auth_env.client.post("/api/v1/auth/login", json={"email": "disabled", "password": "123456"})
    assert disabled.status_code == 403

    missing = auth_env.client.post("/api/v1/auth/login", json={"password": "123456"})
    assert missing.status_code == 422


def test_refresh_rotates_tokens_and_rejects_access_token(auth_env):
    login = auth_env.client.post("/api/v1/auth/login", json={"email": "admin", "password": "123456"}).json()

    resp = auth_env.client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert resp.status_code == 200
    refreshed = resp.json()
    assert refreshed["access_token"] and refreshed["refresh_token"]
    assert refreshed["user"]["role"] == "admin"
    me = auth_env.client.get("/api/v1/me", headers={"Authorization": f"Bearer {refreshed['access_token']}"})
    assert me.status_code == 200

    # 支持 Authorization: Bearer 传 refresh token
    via_header = auth_env.client.post(
        "/api/v1/auth/refresh",
        headers={"Authorization": f"Bearer {login['refresh_token']}"},
    )
    assert via_header.status_code == 200

    # access token 不能当作 refresh token 使用
    wrong_type = auth_env.client.post("/api/v1/auth/refresh", json={"refresh_token": login["access_token"]})
    assert wrong_type.status_code == 401
    assert auth_env.client.post("/api/v1/auth/refresh", json={"refresh_token": "bad"}).status_code == 401
    assert auth_env.client.post("/api/v1/auth/refresh", json={}).status_code == 401


def test_refresh_rejects_deactivated_user(auth_env):
    login = auth_env.client.post("/api/v1/auth/login", json={"email": "user001", "password": "123456"}).json()
    with auth_env.session_factory() as db:
        db.execute(text("UPDATE users SET is_active = 0 WHERE email = 'user001@ai-radar.local'"))
        db.commit()
    resp = auth_env.client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert resp.status_code == 401
    me = auth_env.client.get("/api/v1/me", headers={"Authorization": f"Bearer {login['access_token']}"})
    assert me.status_code == 401


def test_me_returns_current_user_and_requires_access_token(auth_env):
    assert auth_env.client.get("/api/v1/me").status_code == 401
    assert (
        auth_env.client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    )

    login = auth_env.client.post("/api/v1/auth/login", json={"email": "user001", "password": "123456"}).json()
    me = auth_env.client.get("/api/v1/me", headers={"Authorization": f"Bearer {login['access_token']}"})
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "user001@ai-radar.local"
    assert body["role"] == "viewer"
    assert body["is_active"] is True

    # refresh token 不能用于访问 /me
    wrong = auth_env.client.get("/api/v1/me", headers={"Authorization": f"Bearer {login['refresh_token']}"})
    assert wrong.status_code == 401
    assert wrong.headers.get("www-authenticate") == "Bearer"


def test_disabled_user_access_token_rejected(auth_env):
    with auth_env.session_factory() as db:
        disabled = db.query(User).filter(User.email == "disabled@ai-radar.local").one()
    token = create_access_token(disabled, auth_env.settings)
    assert (
        auth_env.client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    )


# ---------------------------------------------------------------------------
# RBAC 依赖与受保护接口
# ---------------------------------------------------------------------------
def test_role_dependencies_enforce_admin_editor_viewer():
    admin = SimpleNamespace(id=1, role="admin")
    editor = SimpleNamespace(id=2, role="editor")
    viewer = SimpleNamespace(id=3, role="viewer")

    assert require_admin(user=admin) is admin
    assert require_editor(user=admin) is admin
    assert require_viewer(user=admin) is admin
    assert require_editor(user=editor) is editor
    assert require_viewer(user=editor) is editor
    assert require_viewer(user=viewer) is viewer

    for dependency, user in [
        (require_admin, editor),
        (require_admin, viewer),
        (require_editor, viewer),
    ]:
        with pytest.raises(HTTPException) as exc_info:
            dependency(user=user)
        assert exc_info.value.status_code == 403


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _token_for(auth_env, email: str) -> str:
    with auth_env.session_factory() as db:
        user = db.query(User).filter(User.email == email).one()
    return create_access_token(user, auth_env.settings)


PROTECTED_REQUESTS = [
    ("POST", "/api/v1/runs", {"goal": "测试任务"}),
    ("POST", "/api/v1/runs/1/cancel", None),
    ("POST", "/api/v1/runs/1/resume", {"decision": "approve"}),
    ("POST", "/api/v1/reports", {}),
    ("POST", "/api/v1/reports/1/publish", None),
    ("POST", "/api/v1/articles/1/interpret", None),
    ("PATCH", "/api/v1/sources/1", {"enabled": False}),
    ("POST", "/api/v1/sources/1/crawl", None),
    ("GET", "/api/v1/reviews", None),
    ("GET", "/api/v1/reviews/pending", None),
    ("POST", "/api/v1/reviews", {"target_type": "report", "target_id": 1, "verdict": "pass"}),
    ("GET", "/api/v1/subscriptions", None),
    ("POST", "/api/v1/subscriptions", {"target_type": "keyword", "keyword_query": "agent"}),
    ("PATCH", "/api/v1/subscriptions/1", {"active": False}),
    ("DELETE", "/api/v1/subscriptions/1", None),
    ("POST", "/api/v1/subscriptions/run", None),
    ("GET", "/api/v1/notifications", None),
    ("POST", "/api/v1/notifications/read", {}),
    ("POST", "/api/v1/qa", {"question": "什么是 RAG"}),
]


@pytest.mark.parametrize(("method", "path", "body"), PROTECTED_REQUESTS)
def test_protected_endpoints_require_authentication(auth_env, method, path, body):
    resp = auth_env.client.request(method, path, json=body)
    assert resp.status_code == 401, f"{method} {path} -> {resp.status_code}"
    assert resp.headers.get("www-authenticate") == "Bearer"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/v1/runs", {"goal": "测试任务"}),
        ("POST", "/api/v1/runs/1/cancel", None),
        ("POST", "/api/v1/runs/1/resume", {"decision": "approve"}),
        ("POST", "/api/v1/reports", {}),
        ("POST", "/api/v1/reports/1/publish", None),
        ("POST", "/api/v1/articles/1/interpret", None),
        ("POST", "/api/v1/sources/1/crawl", None),
        ("GET", "/api/v1/reviews", None),
        ("GET", "/api/v1/reviews/pending", None),
        ("POST", "/api/v1/reviews", {"target_type": "report", "target_id": 1, "verdict": "pass"}),
        ("POST", "/api/v1/subscriptions/run", None),
    ],
)
def test_viewer_cannot_call_editor_endpoints(auth_env, method, path, body):
    token = _token_for(auth_env, "user001@ai-radar.local")
    resp = auth_env.client.request(method, path, json=body, headers=_bearer(token))
    assert resp.status_code == 403, f"{method} {path} -> {resp.status_code}"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PATCH", "/api/v1/sources/1", {"enabled": False}),
    ],
)
def test_editor_cannot_manage_sources_admin_only(auth_env, method, path, body):
    token = _token_for(auth_env, "editor@ai-radar.local")
    resp = auth_env.client.request(method, path, json=body, headers=_bearer(token))
    assert resp.status_code == 403


def test_subscription_ownership_helper():
    owner = SimpleNamespace(id=2, role="viewer")
    other = SimpleNamespace(id=3, role="viewer")
    admin = SimpleNamespace(id=1, role="admin")
    subscription = SimpleNamespace(user_id=2)
    assert _check_owner(owner, subscription) is None
    assert _check_owner(admin, subscription) is None
    with pytest.raises(HTTPException) as exc_info:
        _check_owner(other, subscription)
    assert exc_info.value.status_code == 403


def test_upsert_user_creates_skips_updates_and_validates(auth_env):
    with auth_env.session_factory() as db:
        user, action = upsert_user(db, email="ops", password="first-pass", role="editor", display_name="Ops")
        assert action == "created"
        assert user.email == "ops@ai-radar.local" and user.role == "editor"
        assert verify_password("first-pass", user.password_hash) is True

        skipped, action = upsert_user(db, email="ops@ai-radar.local", password="other-pass", role="viewer")
        assert action == "skipped"
        assert verify_password("first-pass", skipped.password_hash) is True

        updated, action = upsert_user(
            db, email="ops", password="second-pass", role="admin", display_name="Ops2", update_existing=True
        )
        assert action == "updated"
        assert updated.role == "admin" and updated.display_name == "Ops2"
        assert verify_password("second-pass", updated.password_hash) is True

        with pytest.raises(UserAdminError):
            upsert_user(db, email="bad-role", password="x", role="root")
        with pytest.raises(UserAdminError):
            upsert_user(db, email="empty-pass", password="", role="viewer")
