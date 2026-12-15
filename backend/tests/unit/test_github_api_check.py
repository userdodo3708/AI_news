"""校验 GitHub Releases 信源改用 GitHub REST API 后的健康检查逻辑与种子定义。"""

import sys
from pathlib import Path

import httpx

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from seed_sources import MVP_SOURCES  # noqa: E402
from source_healthcheck import _check_github_api  # noqa: E402

GH_SRC = next(s for s in MVP_SOURCES if s["key"] == "github_releases")


def _make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _releases_payload(n: int = 2) -> list[dict]:
    return [
        {
            "tag_name": f"v1.0.{i}",
            "name": f"Release {i}",
            "html_url": f"https://github.com/langchain-ai/langchain/releases/tag/v1.0.{i}",
            "published_at": f"2026-12-{10 + i:02d}T00:00:00Z",
        }
        for i in range(n)
    ]


def test_seed_uses_github_api_not_atom():
    assert GH_SRC["fetch_method"] == "github_api"
    assert "feed_pattern" not in GH_SRC["config"]
    assert GH_SRC["config"]["api"] == "releases"
    assert len(GH_SRC["config"]["repos"]) == 8


def test_ok_when_api_returns_releases(monkeypatch):
    monkeypatch.setattr("source_healthcheck.time.sleep", lambda _s: None)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_releases_payload(2), headers={"x-ratelimit-limit": "60"})

    status, checks, note = _check_github_api(_make_client(handler), GH_SRC, token="")
    assert status == "ok" and note is None
    assert checks["auth"] is False
    assert len(checks["repos"]) == 2
    first = checks["repos"][0]
    assert first["ok"] is True and first["items"] == 2
    assert first["coverage"] == {"title": 1.0, "link": 1.0, "published": 1.0}
    assert seen[0].url.path.endswith("/repos/langchain-ai/langchain/releases")
    assert "Authorization" not in seen[0].headers
    assert "api.github.com" in seen[0].url.host


def test_token_sent_as_bearer(monkeypatch):
    monkeypatch.setattr("source_healthcheck.time.sleep", lambda _s: None)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_releases_payload(1))

    status, checks, _ = _check_github_api(_make_client(handler), GH_SRC, token="ghp_example")
    assert status == "ok" and checks["auth"] is True
    assert seen[0].headers["authorization"] == "Bearer ghp_example"


def test_unauthenticated_rate_limit_is_broken_with_hint(monkeypatch):
    monkeypatch.setattr("source_healthcheck.time.sleep", lambda _s: None)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"x-ratelimit-limit": "60", "x-ratelimit-remaining": "0", "x-ratelimit-reset": "1797252555"},
        )

    status, checks, note = _check_github_api(_make_client(handler), GH_SRC, token="")
    assert status == "broken"
    assert checks["repos"][0]["rate_limited"] is True
    assert "GITHUB_TOKEN" in note


def test_transient_connection_error_is_retried(monkeypatch):
    monkeypatch.setattr("source_healthcheck.time.sleep", lambda _s: None)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("connection reset", request=request)
        return httpx.Response(200, json=_releases_payload(2))

    status, checks, note = _check_github_api(_make_client(handler), GH_SRC, token="t")
    assert status == "ok" and note is None
    assert all(r["ok"] for r in checks["repos"])
    assert calls["n"] > 2  # 第一个仓库重试了一次


def test_partial_success_is_degraded(monkeypatch):
    monkeypatch.setattr("source_healthcheck.time.sleep", lambda _s: None)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(200, json=_releases_payload(1))
        return httpx.Response(404, json={"message": "Not Found"})

    status, checks, note = _check_github_api(_make_client(handler), GH_SRC, token="t")
    assert status == "degraded"
    assert checks["repos"][0]["ok"] is True and checks["repos"][1]["ok"] is False
    assert note
