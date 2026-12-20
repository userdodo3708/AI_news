"""每信源最小验收样本（TD-17）：用本地 fixture + MockTransport 验证解析，不依赖网络。

样本覆盖一期 15 个信源与 3 个政策源：RSS/Atom、GitHub Releases JSON、Hacker News JSON、
HTML 列表页（含 JS 壳页、GBK 编码、分页、元数据兜底）。
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.collectors.adapters import (
    AdapterError,
    fetch_github_api,
    fetch_html,
    fetch_playwright,
    fetch_rss,
)
from app.collectors.html_extract import (
    SiteSelectors,
    decode_body,
    extract_links,
    extract_metadata,
    pagination_urls,
    parse_datetime_value,
    selectors_for,
)
from app.collectors.ratelimit import DomainRateLimiter
from app.collectors.render import RenderUnavailable

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sources"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": "test"})


def _detail_page(title: str = "Fixture Article", *, published: str = "2026-12-16T08:00:00Z") -> str:
    body = " ".join(["agent"] * 120)
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{title}</title>"
        f"<meta property='article:published_time' content='{published}'>"
        "<meta name='author' content='Fixture Author'>"
        f"</head><body><article><h1>{title}</h1><p>{body}</p></article></body></html>"
    )


# ------------------------------------------------------------------ RSS / Atom
RSS_CASES = [
    ("arxiv_cs_ai.xml", "https://rss.arxiv.org/rss/cs.AI", 2, "Agentic Retrieval"),
    ("arxiv_cs_cl.xml", "https://rss.arxiv.org/rss/cs.CL", 2, "Faithful Summarization"),
    ("arxiv_cs_lg.xml", "https://rss.arxiv.org/rss/cs.LG", 2, "Scaling Laws"),
    ("qbitai.xml", "https://www.qbitai.com/feed", 2, "国产开源大模型"),
    ("techcrunch_ai.xml", "https://techcrunch.com/category/artificial-intelligence/feed/", 2, "Stealth AI startup"),
    ("simonwillison.xml", "https://simonwillison.net/atom/everything/", 2, "Notes on running local embedding models"),
    ("openai_news.xml", "https://openai.com/news/rss.xml", 2, "Introducing new agent tooling"),
    ("deepmind_blog.xml", "https://deepmind.google/blog/rss.xml", 2, "Towards more capable"),
    ("hf_blog.xml", "https://huggingface.co/blog/feed.xml", 2, "Fine-tuning small models"),
    ("google_research_blog.xml", "https://research.google/blog/rss/", 2, "Scaling agents with grounded retrieval"),
    ("microsoft_research_blog.xml", "https://www.microsoft.com/en-us/research/feed/", 2, "Advancing small language models"),
    ("qwen_blog.xml", "https://qwenlm.github.io/blog/index.xml", 2, "Qwen3 Agent Release"),
    ("the_verge_ai.xml", "https://www.theverge.com/rss/index.xml", 2, "AI startup launches agent platform"),
    ("mit_tech_review_ai.xml", "https://www.technologyreview.com/topic/artificial-intelligence/feed", 2, "The state of AI agents"),
    ("latent_space.xml", "https://latent.space/feeds/all.xml", 2, "Agent infrastructure deep dive"),
    ("lilianweng_blog.xml", "https://lilianweng.github.io/index.xml", 2, "Why We Think"),
]


@pytest.mark.parametrize(("name", "feed_url", "expected", "title_part"), RSS_CASES)
def test_rss_fixtures_parse(name: str, feed_url: str, expected: int, title_part: str):
    payload = _fixture(name).encode("utf-8")
    client = _client(lambda req: httpx.Response(200, content=payload, headers={"content-type": "application/rss+xml"}))
    source = SimpleNamespace(name=name, homepage_url=feed_url, feed_url=feed_url, config={"feed_is_entry": True})
    items = fetch_rss(client, source, DomainRateLimiter(0))
    assert len(items) == expected
    assert title_part in items[0].title
    assert items[0].url.startswith("http")
    assert items[0].published_at is not None and items[0].published_at.year == 2026
    assert items[0].content


# ------------------------------------------------------------------ JSON 信源
def test_github_releases_fixture_filters_drafts():
    payload = _fixture("github_releases.json").encode("utf-8")
    client = _client(lambda req: httpx.Response(200, content=payload, headers={"content-type": "application/json"}))
    source = SimpleNamespace(config={"repos": ["example/agent-runtime"], "per_page": 10, "api_base": "https://api.github.com"})
    items = fetch_github_api(client, source, DomainRateLimiter(0), "token")
    assert [item.title for item in items] == [
        "example/agent-runtime: v1.2.0: agent runtime",
        "example/agent-runtime: v1.1.0",
    ]
    assert items[0].author == "octocat" and "checkpoint resume" in (items[0].content or "")


def test_hacker_news_fixture_is_topstories_list():
    payload = _fixture("hacker_news.json").encode("utf-8")
    client = _client(lambda req: httpx.Response(200, content=payload, headers={"content-type": "application/json"}))
    resp = client.get("https://hacker-news.firebaseio.com/v0/topstories.json")
    assert resp.status_code == 200 and isinstance(resp.json(), list) and len(resp.json()) == 5


# ------------------------------------------------------------------ HTML 列表页
HTML_CASES = [
    # (fixture, seed_key, homepage, expected_links, first_url, detail_title)
    (
        "github_trending.html",
        "github_trending",
        "https://github.com/trending",
        2,
        "https://github.com/example/agent-runtime",
        "example/agent-runtime",
    ),
    (
        "anthropic_news.html",
        "anthropic_news",
        "https://www.anthropic.com/news",
        2,
        "https://www.anthropic.com/news/claude-agent-update",
        "Claude agent update",
    ),
    (
        "hf_daily_papers.html",
        "hf_daily_papers",
        "https://huggingface.co/papers",
        2,
        "https://huggingface.co/papers/2612.00001",
        "Agentic Retrieval with Tool Feedback",
    ),
    (
        "eu_ai_act.html",
        "eu_ai_act",
        "https://artificialintelligenceact.eu/",
        3,
        "https://artificialintelligenceact.eu/the-act/overview",
        "The Act: overview",
    ),
    (
        "nist_ai.html",
        "nist_ai",
        "https://www.nist.gov/artificial-intelligence",
        2,
        "https://www.nist.gov/news-events/news/nist-releases-ai-guidance",
        "NIST releases new AI guidance",
    ),
]


@pytest.mark.parametrize(("name", "seed_key", "homepage", "expected", "first_url", "detail_title"), HTML_CASES)
def test_html_fixtures_parse(name: str, seed_key: str, homepage: str, expected: int, first_url: str, detail_title: str):
    listing = _fixture(name).encode("utf-8")
    detail = _detail_page(detail_title).encode("utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in ("/trending", "/news", "/papers", "/artificial-intelligence") or request.url.path == "/":
            return httpx.Response(200, content=listing, headers={"content-type": "text/html; charset=utf-8"})
        return httpx.Response(200, content=detail, headers={"content-type": "text/html; charset=utf-8"})

    client = _client(handler)
    source = SimpleNamespace(name=name, homepage_url=homepage, config={"seed_key": seed_key})
    items = fetch_html(client, source, DomainRateLimiter(0), max_items=10)
    assert len(items) == expected
    assert items[0].url == first_url
    assert items[0].title == detail_title
    assert items[0].raw_meta["selector_key"] == seed_key
    assert items[0].raw_meta["encoding"] == "utf-8"
    assert len(items[0].content or "") > 100
    assert items[0].author == "Fixture Author"


def test_jiqizhixin_js_shell_requires_render_and_uses_playwright():
    shell = _fixture("jiqizhixin.html").encode("utf-8")
    rendered = _fixture("jiqizhixin_rendered.html").encode("utf-8")
    detail = _detail_page("新一代智能体框架开源").encode("utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(200, content=shell, headers={"content-type": "text/html; charset=utf-8"})
        return httpx.Response(200, content=detail, headers={"content-type": "text/html; charset=utf-8"})

    source = SimpleNamespace(name="机器之心", homepage_url="https://www.jiqizhixin.com/", config={"seed_key": "jiqizhixin"})
    with pytest.raises(AdapterError):
        fetch_html(_client(handler), source, DomainRateLimiter(0))

    renderer = lambda url, wait_selector=None: rendered.decode("utf-8")  # noqa: E731
    items = fetch_html(_client(handler), source, DomainRateLimiter(0), renderer=renderer)
    assert len(items) == 2
    assert items[0].url == "https://www.jiqizhixin.com/articles/2026-12-16-agent-framework"
    assert items[0].raw_meta["render"] == "playwright"
    assert items[0].content


def test_cac_gbk_encoding_title_and_pagination():
    page1 = _fixture("cac_gov_cn.html").encode("gb18030")
    page2 = _fixture("cac_gov_cn_index2.html").encode("gb18030")
    detail = _detail_page("生成式人工智能服务管理暂行办法实施情况通报").encode("gb18030")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/index_1.htm":
            return httpx.Response(200, content=page2, headers={"content-type": "text/html"})
        if request.url.path == "/":
            return httpx.Response(200, content=page1, headers={"content-type": "text/html"})
        return httpx.Response(200, content=detail, headers={"content-type": "text/html"})

    source = SimpleNamespace(
        name="国家网信办",
        homepage_url="http://www.cac.gov.cn/",
        config={"seed_key": "cac_gov_cn", "pagination": {"mode": "path", "pattern": "index_{page}.htm", "start": 1, "max_pages": 2}},
    )
    items = fetch_html(_client(handler), source, DomainRateLimiter(0), max_items=10)
    urls = [item.url for item in items]
    assert len(items) == 5
    assert "http://www.cac.gov.cn/2026-12/16/c_123456.htm" in urls
    assert "http://www.cac.gov.cn/2026-12/13/c_123459.htm" in urls  # 第二页
    assert items[0].title.startswith("生成式人工智能")
    assert items[0].raw_meta["encoding"] == "gb18030"
    assert items[0].raw_meta["render"] == "http"
    assert len(items[0].raw_meta["pages"]) == 2


def test_fetch_playwright_falls_back_when_renderer_unavailable():
    listing = _fixture("github_trending.html").encode("utf-8")
    detail = _detail_page("example/agent-runtime").encode("utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/trending":
            return httpx.Response(200, content=listing, headers={"content-type": "text/html; charset=utf-8"})
        return httpx.Response(200, content=detail, headers={"content-type": "text/html; charset=utf-8"})

    source = SimpleNamespace(name="GitHub Trending", homepage_url="https://github.com/trending", config={"seed_key": "github_trending"})

    def unavailable(url, wait_selector=None):
        raise RenderUnavailable("Executable doesn't exist; run playwright install chromium")

    items = fetch_playwright(_client(handler), source, DomainRateLimiter(0), renderer=unavailable)
    assert len(items) == 2
    assert items[0].raw_meta["render"] == "fallback_http"
    assert "Playwright 不可用" in items[0].raw_meta["render_note"]


def test_fetch_playwright_uses_rendered_listing():
    rendered = _fixture("jiqizhixin_rendered.html")
    detail = _detail_page("新一代智能体框架开源")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=detail.encode("utf-8"), headers={"content-type": "text/html; charset=utf-8"})

    source = SimpleNamespace(name="机器之心", homepage_url="https://www.jiqizhixin.com/", config={"seed_key": "jiqizhixin"})
    items = fetch_playwright(
        _client(handler), source, DomainRateLimiter(0),
        renderer=lambda url, wait_selector=None: rendered,
    )
    assert len(items) == 2
    assert items[0].raw_meta["render"] == "playwright"


# ------------------------------------------------------------------ 解析工具
def test_decode_body_prefers_meta_charset_over_wrong_header():
    html = '<html><head><meta charset="gb2312"></head><body>中文标题</body></html>'
    text, encoding = decode_body(html.encode("gb18030"), "text/html; charset=utf-8")
    assert "中文标题" in text and encoding == "gb18030"


def test_metadata_fallback_og_and_json_ld():
    page = (
        "<html><head><title>Site | Article</title>"
        "<meta property='og:title' content='OG Title From Meta'>"
        "<meta property='article:published_time' content='2026-12-16T09:30:00+08:00'>"
        "</head><body><h1>Body Title</h1></body></html>"
    )
    meta = extract_metadata(page, SiteSelectors())
    assert meta["title"] == "OG Title From Meta"
    assert meta["published_at"] is not None and meta["published_at"].year == 2026

    ld_page = (
        "<html><head><title></title>"
        "<script type='application/ld+json'>{\"headline\": \"LD Headline\", \"datePublished\": \"2026-12-15\","
        " \"author\": {\"name\": \"LD Author\"}}</script></head><body></body></html>"
    )
    ld_meta = extract_metadata(ld_page, SiteSelectors())
    assert ld_meta["title"] == "LD Headline" and ld_meta["author"] == "LD Author"


def test_title_strip_and_published_datetime_variants():
    page = "<html><head><title>人工智能安全治理框架发布 | NIST</title></head><body><h1>人工智能安全治理框架发布 | NIST</h1></body></html>"
    selectors = SiteSelectors(title_strip=r"\s*\|\s*NIST\s*$")
    assert extract_metadata(page, selectors)["title"] == "人工智能安全治理框架发布"
    assert parse_datetime_value("December 16, 2026") is not None
    assert parse_datetime_value("2026年12月16日") is not None
    assert parse_datetime_value("not a date") is None


def test_pagination_urls_modes():
    query = pagination_urls("https://example.com/news?lang=en", {"mode": "query", "param": "page", "max_pages": 3})
    assert query == ["https://example.com/news?lang=en", "https://example.com/news?lang=en&page=1", "https://example.com/news?lang=en&page=2"]
    path = pagination_urls("http://www.cac.gov.cn/index.htm", {"mode": "path", "pattern": "index_{page}.htm", "max_pages": 2})
    assert path == ["http://www.cac.gov.cn/index.htm", "http://www.cac.gov.cn/index_1.htm"]
    template = pagination_urls(
        "https://example.com/list", {"mode": "template", "url_template": "https://example.com/list/{page}", "max_pages": 2}
    )
    assert template == ["https://example.com/list", "https://example.com/list/1"]


def test_selectors_override_and_generic_fallback():
    source = SimpleNamespace(
        homepage_url="https://unknown.example.com/",
        config={"seed_key": "unknown_site", "selectors": {"article_links": "a[href^='/post/']", "link_include": "^/post/"}},
    )
    selectors = selectors_for(source)
    assert selectors.article_links == "a[href^='/post/']"
    links = extract_links(
        "<html><body><a href='/post/1'>One</a><a href='/about'>About</a></body></html>",
        "https://unknown.example.com/",
        selectors,
    )
    assert [url for url, _ in links] == ["https://unknown.example.com/post/1"]
