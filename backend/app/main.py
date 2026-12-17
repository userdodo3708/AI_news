"""FastAPI 入口。"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.api.v1.router import router as v1_router
from app.core.config import get_settings
from app.core.security_checks import evaluate_settings, format_issues, has_errors
from app.db.session import engine

logger = logging.getLogger(__name__)


def _check_db() -> tuple[bool, str | None]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _check_redis() -> tuple[bool, str | None]:
    try:
        import redis

        client = redis.from_url(get_settings().redis_url, socket_connect_timeout=2, socket_timeout=2)
        try:
            client.ping()
        finally:
            client.close()
        return True, None
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def create_app() -> FastAPI:
    settings = get_settings()
    security_issues = evaluate_settings(settings)
    if security_issues:
        logger.warning("安全配置检查：%s", format_issues(security_issues))
    if settings.app_env == "production" and has_errors(security_issues):
        raise RuntimeError("生产环境安全配置不完整，拒绝启动：\n" + format_issues(security_issues))
    app = FastAPI(title=settings.app_name, version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(v1_router, prefix="/api/v1")

    @app.get("/healthz", tags=["system"])
    def healthz() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/readyz", tags=["system"])
    def readyz() -> JSONResponse:
        db_ok, db_err = _check_db()
        redis_ok, redis_err = _check_redis()
        llm_configured = {tier: settings.llm(tier).configured for tier in ("small", "medium", "strong")}
        checks = {
            "database": {"ok": db_ok, "error": db_err},
            "redis": {"ok": redis_ok, "error": redis_err},
            "llm_configured": llm_configured,
            "embedding": {"model": settings.embedding_model, "dim": settings.embedding_dim},
            "security": {
                "errors": sum(1 for issue in security_issues if issue.severity == "error"),
                "warnings": sum(1 for issue in security_issues if issue.severity == "warning"),
                "codes": [issue.code for issue in security_issues],
            },
        }
        ready = db_ok  # Redis/LLM 未配置不阻塞 API 就绪，仅反映在 checks 中
        return JSONResponse(
            status_code=200 if ready else 503,
            content={"status": "ok" if ready else "not_ready", "checks": checks},
        )

    return app


app = create_app()
