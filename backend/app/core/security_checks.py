"""生产环境安全配置检查（NFR-SEC-02 / TD-D12 / TD-D26）。

用途：
- 应用启动时（`APP_ENV=production`）校验 JWT 密钥、CORS、数据库密码、Webhook 签名等关键配置；
- `scripts/security_check.py` 在部署前离线检查，并可连接数据库检查默认账号是否仍为弱密码。

所有检查只读取配置，不打印任何密钥原文。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings

MIN_JWT_SECRET_LENGTH = 32

# 模板/示例中出现过的占位密钥，生产环境必须替换
WEAK_JWT_SECRETS = {
    "",
    "change-me-in-production",
    "change-me-to-a-long-random-string",
    "changeme",
    "secret",
    "jwt-secret",
}

_DB_URL_RE = re.compile(r"^[a-zA-Z0-9+._-]+://(?P<user>[^:@/]+)(?::(?P<password>[^@/]*))?@(?P<host>[^/]+)")


@dataclass(frozen=True)
class SecurityIssue:
    code: str
    severity: str  # error / warning
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


def database_url_has_password(url: str) -> bool:
    """判断数据库连接串是否显式包含非空密码。"""
    match = _DB_URL_RE.match((url or "").strip())
    return bool(match and match.group("password"))


def evaluate_settings(settings: Settings) -> list[SecurityIssue]:
    """检查与部署环境相关的安全配置；开发环境默认不产生错误项。"""
    issues: list[SecurityIssue] = []
    if settings.app_env != "production":
        return issues

    jwt_secret = (settings.jwt_secret or "").strip()
    if jwt_secret.lower() in WEAK_JWT_SECRETS or len(jwt_secret) < MIN_JWT_SECRET_LENGTH:
        issues.append(
            SecurityIssue(
                "SEC-JWT",
                "error",
                f"JWT_SECRET 不能使用默认/占位值，且长度需 ≥ {MIN_JWT_SECRET_LENGTH} 字符",
            )
        )

    if any(origin.strip() == "*" for origin in settings.cors_origin_list):
        issues.append(SecurityIssue("SEC-CORS", "error", "CORS_ORIGINS 不能为通配符 *（生产需填具体域名）"))

    if not database_url_has_password(settings.database_url):
        issues.append(
            SecurityIssue(
                "SEC-DB",
                "error",
                "DATABASE_URL 未包含密码：生产必须启用 PostgreSQL 密码认证（scram-sha-256）",
            )
        )

    if settings.webhook_url and not (settings.webhook_signing_secret or "").strip():
        issues.append(SecurityIssue("SEC-WEBHOOK", "error", "配置了 WEBHOOK_URL 时必须设置 WEBHOOK_SIGNING_SECRET"))

    if settings.s3_endpoint_url and (settings.s3_secret_key or "").strip() in {"", "change-me-minio-secret"}:
        issues.append(SecurityIssue("SEC-S3", "warning", "S3_SECRET_KEY 仍为默认/空值，请更换对象存储密钥"))

    for label, password in (
        ("BOOTSTRAP_ADMIN_PASSWORD", settings.bootstrap_admin_password),
        ("BOOTSTRAP_USER_PASSWORD", settings.bootstrap_user_password),
    ):
        if not password:
            continue
        from app.services.users import password_policy_errors

        errors = password_policy_errors(password, settings=settings)
        if errors:
            issues.append(SecurityIssue("SEC-BOOTSTRAP", "error", f"{label} 不符合密码策略：{'；'.join(errors)}"))

    return issues


def evaluate_default_accounts(db: Any, settings: Settings) -> list[SecurityIssue]:
    """检查默认账号是否仍使用开发弱密码（需数据库会话）。"""
    from sqlalchemy import func, select

    from app.db.models import User
    from app.services.users import DEFAULT_USERS, is_dev_default_password

    issues: list[SecurityIssue] = []
    for item in DEFAULT_USERS:
        email = item["email"]
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None and is_dev_default_password(user.password_hash):
            severity = "error" if settings.app_env == "production" else "warning"
            issues.append(
                SecurityIssue(
                    "SEC-DEFAULT-ACCOUNT",
                    severity,
                    f"账号 {email} 仍使用开发默认密码：请运行 scripts/create_user.py --update-existing 或停用该账号",
                )
            )
    return issues


def has_errors(issues: list[SecurityIssue]) -> bool:
    return any(issue.severity == "error" for issue in issues)


def format_issues(issues: list[SecurityIssue]) -> str:
    if not issues:
        return "未发现安全问题"
    lines = []
    for issue in issues:
        marker = "ERROR" if issue.severity == "error" else "WARN"
        lines.append(f"[{marker}] {issue.code}: {issue.message}")
    return "\n".join(lines)
