"""生产安全配置检查单测（NFR-SEC-02 / TD-D12 / TD-D26）。"""

from __future__ import annotations

from app.core.config import Settings
from app.core.security_checks import (
    database_url_has_password,
    evaluate_settings,
    format_issues,
    has_errors,
)


def _settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "app_env": "production",
        "jwt_secret": "x" * 48,
        "cors_origins": "https://radar.example.com",
        "database_url": "postgresql+psycopg://airadar:Str0ng-Db-Pass@postgres:5432/airadar",
    }
    base.update(overrides)
    return Settings(**base)


def test_development_environment_has_no_blocking_issues():
    settings = Settings(_env_file=None, app_env="development")
    assert evaluate_settings(settings) == []


def test_production_requires_strong_jwt_and_password():
    settings = _settings(jwt_secret="change-me-in-production", database_url="postgresql+psycopg://airadar@postgres:5432/airadar")
    issues = evaluate_settings(settings)
    codes = {issue.code for issue in issues}
    assert "SEC-JWT" in codes
    assert "SEC-DB" in codes
    assert has_errors(issues) is True


def test_production_rejects_wildcard_cors_and_missing_webhook_secret():
    settings = _settings(cors_origins="*", webhook_url="https://hook.example.com")
    codes = {issue.code for issue in evaluate_settings(settings)}
    assert "SEC-CORS" in codes
    assert "SEC-WEBHOOK" in codes


def test_production_accepts_strong_configuration():
    assert evaluate_settings(_settings()) == []


def test_production_flags_weak_bootstrap_password():
    settings = _settings(bootstrap_admin_password="123456")
    codes = {issue.code for issue in evaluate_settings(settings)}
    assert "SEC-BOOTSTRAP" in codes


def test_database_url_password_detection():
    assert database_url_has_password("postgresql+psycopg://u:p@localhost:5432/db") is True
    assert database_url_has_password("postgresql+psycopg://u:@localhost:5432/db") is False
    assert database_url_has_password("postgresql+psycopg://u@localhost:5432/db") is False
    assert database_url_has_password("") is False


def test_format_issues_marks_severity():
    settings = _settings(jwt_secret="short", bootstrap_admin_password="123456")
    text = format_issues(evaluate_settings(settings))
    assert "[ERROR] SEC-JWT" in text
    assert "[ERROR] SEC-BOOTSTRAP" in text
