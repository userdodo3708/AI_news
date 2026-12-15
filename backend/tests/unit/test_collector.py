"""Collector 适配器、去重工具与限速器测试（MockTransport，无网络、无数据库）。"""

from types import SimpleNamespace

import httpx
import pytest

from app.collectors.adapters import (
    AdapterError,
    SignalsOnlySource,
    fetch_github_api,
    fetch_html,
    fetch_rss,
)
from app.collectors.ratelimit import DomainRateLimiter
from app.collectors.service import _fetch_with_compliance, clean_json, clean_text
from app.core.config import Settings
from app.pipeline.dedup import from_signed_64, hamming_distance, simhash64, to_signed_64

RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Example</title>
<item>
  <title>First Post About Agents</title>
  <link>https://example.com/posts/1</link>
  <author>alice@example.com (Alice)</author>
  <pubDate>Mon, 14 Dec 2026 00:00:00 +0000</pubDate>
  <description>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt; summary text&lt;/p&gt;</description>
</item>
<item>
  <title>Second Post</title>
  <link>https://example.com/posts/2?utm_source=rss</link>
  <description>Other summary</description>
</item>
</channel></rss>
"""


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": "test"})


def test_fetch_rss_parses_entries():
    client = _client(lambda req: httpx.Response(200, text=RSS_XML, headers={"content-type": "application/rss+xml"}))
    source = SimpleNamespace(
        name="Example RSS", homepage_url="https://example.com/rss", feed_url=None, config={"feed_is_entry": True}
    )
    items = fetch_rss(client, source, DomainRateLimiter(0))
    assert len(items) == 2
    first = items[0]
    assert first.url == "https://example.com/posts/1" and first.title == "First Post About Agents"
    assert first.author and "Alice" in first.author
    assert first.published_at is not None and first.published_at.year == 2026
    assert first.content == "Hello world summary text"
    assert items[1].url.endswith("?utm_source=rss")


def test_fetch_rss_discovers_feed_from_homepage():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(
                200,
                text='<html><head><link rel="alternate" type="application/rss+xml" href="/feed.xml"></head></html>',
            )
        if request.url.path == "/feed.xml":
            return httpx.Response(200, text=RSS_XML)
        return httpx.Response(404)

    client = _client(handler)
    source = SimpleNamespace(name="Example", homepage_url="https://example.com/", feed_url=None, config={})
    items = fetch_rss(client, source, DomainRateLimiter(0))
    assert len(items) == 2 and items[0].raw_meta["feed_url"] == "https://example.com/feed.xml"


def test_fetch_rss_http_error_raises_adapter_error():
    client = _client(lambda req: httpx.Response(503, text="down"))
    source = SimpleNamespace(name="X", homepage_url="https://example.com/feed", feed_url="https://example.com/feed", config={})
    with pytest.raises(AdapterError):
        fetch_rss(client, source, DomainRateLimiter(0))


def test_fetch_github_api_and_auth_header():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "tag_name": "v1.0.0",
                    "name": "Release 1.0",
                    "html_url": "https://github.com/org/repo/releases/tag/v1.0.0",
                    "published_at": "2026-12-13T08:00:00Z",
                    "draft": False,
                    "body": "## Changes\n- new feature",
                    "author": {"login": "octocat"},
                },
                {"tag_name": "v0.9", "name": "draft", "html_url": "https://github.com/org/repo/releases/tag/v0.9", "draft": True},
            ],
        )

    client = _client(handler)
    source = SimpleNamespace(config={"repos": ["org/repo"], "per_page": 5, "api_base": "https://api.github.com"})
    items = fetch_github_api(client, source, DomainRateLimiter(0), "tok-123")
    assert len(items) == 1
    item = items[0]
    assert item.title == "org/repo: Release 1.0" and item.author == "octocat"
    assert item.url.endswith("/releases/tag/v1.0.0") and item.published_at.year == 2026
    assert "new feature" in (item.content or "")
    req = seen[0]
    assert req.url.path == "/repos/org/repo/releases" and req.headers["authorization"] == "Bearer tok-123"


def test_fetch_github_api_rate_limit_raises():
    client = _client(lambda req: httpx.Response(403, json={"message": "API rate limit exceeded"}))
    source = SimpleNamespace(config={"repos": ["org/repo"]})
    with pytest.raises(AdapterError):
        fetch_github_api(client, source, DomainRateLimiter(0), None)


def test_fetch_html_extracts_article_links_and_skips_nav():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/news":
            return httpx.Response(
                200,
                text=(
                    '<html><head><title>News</title></head><body>'
                    '<a href="/login">Login</a><a href="/privacy">Privacy</a>'
                    '<a href="/news/new-model">New Model</a><a href="/news/agent-bench">Agent Bench</a>'
                    "</body></html>"
                ),
            )
        if request.url.path == "/news/new-model":
            body = "<html><head><title>New Model Released</title></head><body><p>" + "details " * 60 + "</p></body></html>"
            return httpx.Response(200, text=body)
        if request.url.path == "/news/agent-bench":
            body = "<html><head><title>Agent Bench</title></head><body><p>" + "bench " * 60 + "</p></body></html>"
            return httpx.Response(200, text=body)
        return httpx.Response(404)

    client = _client(handler)
    source = SimpleNamespace(name="Example News", homepage_url="https://example.com/news")
    items = fetch_html(client, source, DomainRateLimiter(0), max_items=5)
    assert [i.title for i in items] == ["New Model Released", "Agent Bench"]
    assert items[0].url == "https://example.com/news/new-model" and len(items[0].content or "") > 100


def test_fetch_html_js_shell_raises():
    client = _client(lambda req: httpx.Response(200, text='<html><head><title>App</title></head><body><div id="root"></div></body></html>'))
    source = SimpleNamespace(name="SPA", homepage_url="https://spa.example.com/")
    with pytest.raises(AdapterError):
        fetch_html(client, source, DomainRateLimiter(0))


def test_signals_only_source_raises_signals_only():
    source = SimpleNamespace(fetch_method="rss", config={"signals_only": True}, homepage_url="https://hn.example/")
    with pytest.raises(SignalsOnlySource):
        _fetch_with_compliance(
            source,
            client=_client(lambda r: httpx.Response(500)),
            robots=None,  # type: ignore[arg-type]
            limiter=DomainRateLimiter(0),
            settings=Settings(_env_file=None),
            max_items=None,
        )


def test_simhash_identical_near_and_far():
    base = (
        "OpenAI today announced a new flagship reasoning model that improves agent workflows, tool calling, "
        "long context handling and coding benchmarks. The release includes updated safety evaluations, lower "
        "latency, better multilingual performance and a new developer API with streaming support. Researchers "
        "say the model shows strong results on mathematics, retrieval augmented generation and multi step "
        "planning tasks. Pricing will be published next week and enterprise customers can request early "
        "access through the official documentation portal."
    )
    near = base.replace("next week", "next month")
    far = "本地天气晴朗适合出门散步并且明天可能有小雨记得带伞周末适合去公园野餐"
    h_base, h_near, h_far = simhash64(base), simhash64(near), simhash64(far)
    assert hamming_distance(h_base, h_base) == 0
    assert hamming_distance(h_base, h_near) <= 3
    assert hamming_distance(h_base, h_far) > 10
    assert simhash64("") == 0


def test_signed_64_roundtrip():
    for value in (0, 1, (1 << 63) - 1, 1 << 63, (1 << 64) - 1):
        signed = to_signed_64(value)
        assert -(1 << 63) <= signed < (1 << 63)
        assert from_signed_64(signed) == value


def test_clean_text_and_json_strip_nul_characters():
    assert clean_text("a\x00b") == "ab"
    assert clean_text(None) is None
    assert clean_json({"title": "x\x00y", "list": ["\x00z", 1], "n": 2}) == {"title": "xy", "list": ["z", 1], "n": 2}


def test_domain_rate_limiter_waits_per_domain():
    now = {"t": 0.0}
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now["t"] += seconds

    limiter = DomainRateLimiter(2.0, clock=lambda: now["t"], sleep=sleep)
    assert limiter.wait("https://a.example.com/1") == 0.0
    assert limiter.wait("https://a.example.com/2") == 2.0  # 同域名需要等待
    now["t"] += 5.0
    assert limiter.wait("https://b.example.com/1") == 0.0  # 不同域名互不影响
    assert slept == [2.0]
