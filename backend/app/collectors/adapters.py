"""信源适配器：rss（feedparser）/ html（trafilatura）/ github_api（GitHub REST）/ api。

每个适配器返回 List[RawItem]；失败抛出 AdapterError（由 Collector 服务记录到 crawl_runs 与 sources）。
"""

from __future__ import annotations

import calendar
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin

import httpx

from app.collectors.html_extract import (
    SiteSelectors,
    decode_body,
    extract_content,
    extract_links,
    extract_metadata,
    pagination_urls,
    selector_hit_count,
    selectors_for,
    visible_text_length,
)
from app.collectors.html_extract import strip_html as _strip_html
from app.collectors.ratelimit import DomainRateLimiter
from app.collectors.render import RenderUnavailable, render_html

logger = logging.getLogger(__name__)

FEED_TYPES = ("application/rss+xml", "application/atom+xml", "application/rdf+xml")
FEED_SUFFIXES = ("feed", "feed.xml", "rss", "rss.xml", "rss/", "feed/", "index.xml", "atom.xml")


class AdapterError(RuntimeError):
    """适配器抓取或解析失败。"""


class SignalsOnlySource(AdapterError):
    """仅用于热度信号、不产出文章的信源（如 Hacker News）。"""


@dataclass
class RawItem:
    url: str
    title: str
    author: str | None = None
    published_at: datetime | None = None
    content: str | None = None
    http_status: int | None = None
    raw_meta: dict[str, Any] = field(default_factory=dict)


# ------------------------------------------------------------------ HTML 工具
class _FeedLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "link":
            return
        attr = {k.lower(): (v or "") for k, v in attrs}
        if "alternate" in attr.get("rel", "").lower() and any(t in attr.get("type", "").lower() for t in FEED_TYPES):
            if attr.get("href"):
                self.links.append(attr["href"])


def _struct_to_dt(struct_time: Any) -> datetime | None:
    if not struct_time:
        return None
    try:
        return datetime.fromtimestamp(calendar.timegm(struct_time), tz=UTC)
    except (TypeError, ValueError, OverflowError):
        return None


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


# ------------------------------------------------------------------ RSS / Atom
def _discover_feed(client: httpx.Client, limiter: DomainRateLimiter, homepage_url: str) -> str | None:
    limiter.wait(homepage_url)
    try:
        resp = client.get(homepage_url, follow_redirects=True)
    except httpx.HTTPError:
        return None
    if resp.status_code != 200:
        return None
    parser = _FeedLinkParser()
    parser.feed(resp.text)
    for href in parser.links:
        return urljoin(str(resp.url), href)
    base = str(resp.url).rstrip("/") + "/"
    for suffix in FEED_SUFFIXES:
        candidate = urljoin(base, suffix)
        limiter.wait(candidate)
        try:
            probe = client.get(candidate, follow_redirects=True)
        except httpx.HTTPError:
            continue
        head = probe.text[:600].lower()
        if probe.status_code == 200 and ("<rss" in head or "<feed" in head):
            return candidate
    return None


def fetch_rss(client: httpx.Client, source: Any, limiter: DomainRateLimiter, *, max_items: int | None = None) -> list[RawItem]:
    cfg = source.config or {}
    feed_url = source.feed_url
    if not feed_url:
        feed_url = source.homepage_url if cfg.get("feed_is_entry") else _discover_feed(client, limiter, source.homepage_url)
    if not feed_url:
        raise AdapterError("未发现 RSS/Atom feed 地址")
    limiter.wait(feed_url)
    try:
        resp = client.get(feed_url, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise AdapterError(f"RSS 请求失败: {type(exc).__name__}") from None
    if resp.status_code != 200:
        raise AdapterError(f"RSS HTTP {resp.status_code}: {feed_url}")
    try:
        import feedparser
    except ImportError:
        raise AdapterError("缺少 feedparser 依赖") from None
    parsed = feedparser.parse(resp.content)
    items: list[RawItem] = []
    for e in parsed.entries:
        link = (e.get("link") or "").strip()
        if not link:
            continue
        title = " ".join((e.get("title") or "").split()) or "(untitled)"
        summary = e.get("summary") or ""
        content_html = e["content"][0].get("value", "") if e.get("content") else ""
        text = _strip_html(content_html or summary)
        items.append(
            RawItem(
                url=link,
                title=title,
                author=e.get("author") or None,
                published_at=_struct_to_dt(e.get("published_parsed") or e.get("updated_parsed")),
                content=text or None,
                http_status=resp.status_code,
                raw_meta={"feed_url": feed_url, "summary": _strip_html(summary)[:500]},
            )
        )
    if not items:
        raise AdapterError("RSS 解析结果为空（可能页面结构变化或 feed 不可用）")
    return items[:max_items] if max_items else items


# ------------------------------------------------------------------ GitHub API（Q20）
def fetch_github_api(
    client: httpx.Client,
    source: Any,
    limiter: DomainRateLimiter,
    token: str | None,
    *,
    max_items: int | None = None,
) -> list[RawItem]:
    cfg = source.config or {}
    repos: list[str] = cfg.get("repos") or []
    api_base = str(cfg.get("api_base") or "https://api.github.com").rstrip("/")
    per_page = int(cfg.get("per_page") or 10)
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": str(cfg.get("api_version") or "2022-11-28")}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    items: list[RawItem] = []
    errors: list[str] = []
    for repo in repos:
        url = f"{api_base}/repos/{repo}/releases?per_page={per_page}"
        limiter.wait(api_base)
        try:
            resp = client.get(url, headers=headers, follow_redirects=True)
        except httpx.TransportError as exc:
            errors.append(f"{repo}: {type(exc).__name__}")
            continue
        if resp.status_code in (403, 429):
            raise AdapterError(f"GitHub API 限流或拒绝（HTTP {resp.status_code}）")
        if resp.status_code != 200:
            errors.append(f"{repo}: HTTP {resp.status_code}")
            continue
        for rel in resp.json():
            if rel.get("draft") or not rel.get("html_url"):
                continue
            body = rel.get("body") or ""
            items.append(
                RawItem(
                    url=rel["html_url"],
                    title=f"{repo}: {rel.get('name') or rel.get('tag_name') or 'release'}".strip(),
                    author=(rel.get("author") or {}).get("login"),
                    published_at=_parse_iso_dt(rel.get("published_at")),
                    content=body or None,
                    http_status=resp.status_code,
                    raw_meta={"repo": repo, "tag": rel.get("tag_name"), "prerelease": bool(rel.get("prerelease")), "summary": body[:500]},
                )
            )
        if max_items and len(items) >= max_items:
            break
    if not items and errors:
        raise AdapterError("GitHub API 请求失败: " + "; ".join(errors[:3]))
    return items[:max_items] if max_items else items


# ------------------------------------------------------------------ HTML 列表页
def _call_renderer(renderer: Any, url: str, selectors: SiteSelectors) -> str | None:
    """调用渲染器；不可用或失败返回 None（调用方降级为 HTTP 抓取）。"""
    if renderer is None:
        return None
    try:
        try:
            return renderer(url, wait_selector=selectors.render_wait or None)
        except TypeError:  # 测试替身可能只接受 url
            return renderer(url)
    except RenderUnavailable as exc:
        logger.info("Playwright 不可用，降级 HTTP 抓取: %s（%s）", url, exc)
        return None
    except Exception as exc:  # noqa: BLE001  渲染异常不阻塞采集
        logger.warning("Playwright 渲染异常，降级 HTTP 抓取: %s（%s）", url, exc)
        return None


def _load_html_page(
    client: httpx.Client,
    limiter: DomainRateLimiter,
    url: str,
    selectors: SiteSelectors,
    *,
    renderer: Any = None,
    render_threshold: int = 500,
) -> dict[str, Any]:
    """抓取并解码单页；正文过短且允许渲染时尝试 Playwright。"""
    limiter.wait(url)
    try:
        resp = client.get(url, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise AdapterError(f"HTML 请求失败: {type(exc).__name__}") from None
    if resp.status_code != 200:
        raise AdapterError(f"HTML HTTP {resp.status_code}: {url}")
    page, encoding = decode_body(resp.content, resp.headers.get("content-type"))
    final_url = str(resp.url)
    used_render = False
    if selectors.render in ("auto", "playwright") and visible_text_length(page) < render_threshold:
        rendered = _call_renderer(renderer, url, selectors)
        if rendered:
            page, used_render = rendered, True
    return {
        "page": page,
        "final_url": final_url,
        "encoding": encoding,
        "render": "playwright" if used_render else "http",
        "http_status": resp.status_code,
    }


def _fetch_details(
    client: httpx.Client,
    limiter: DomainRateLimiter,
    candidates: list[tuple[str, str]],
    selectors: SiteSelectors,
    *,
    max_items: int,
    renderer: Any = None,
    render: str = "http",
) -> list[RawItem]:
    items: list[RawItem] = []
    for href, anchor_text in candidates[:max_items]:
        try:
            detail = _load_html_page(client, limiter, href, selectors, renderer=renderer)
        except AdapterError:
            continue
        meta = extract_metadata(detail["page"], selectors)
        content = extract_content(detail["page"], selectors)
        if len(content) < selectors.min_content_chars and not detail["render"] == "playwright":
            rendered = _call_renderer(renderer, href, selectors)
            if rendered:
                detail.update({"page": rendered, "render": "playwright"})
                meta = extract_metadata(rendered, selectors)
                content = extract_content(rendered, selectors)
        items.append(
            RawItem(
                url=href,
                title=(meta["title"] or anchor_text or "(untitled)")[:500],
                author=meta["author"],
                published_at=meta["published_at"],
                content=content or None,
                http_status=detail["http_status"],
                raw_meta={
                    "summary": (content or anchor_text)[:500],
                    "encoding": detail["encoding"],
                    "render": detail["render"] if detail["render"] == "playwright" else render,
                    "selector_key": selectors.key,
                },
            )
        )
        if len(items) >= max_items:
            break
    return items


def fetch_html(
    client: httpx.Client,
    source: Any,
    limiter: DomainRateLimiter,
    *,
    max_items: int = 10,
    renderer: Any = None,
) -> list[RawItem]:
    """HTML 列表页：站点选择器/编码兜底/元数据抽取/可选分页与 Playwright 渲染。"""
    cfg = getattr(source, "config", None) or {}
    selectors = selectors_for(source)
    page_cfg = dict(selectors.pagination or {})
    if isinstance(cfg.get("pagination"), dict):
        page_cfg.update(cfg["pagination"])
    max_pages = max(1, int(cfg.get("pagination_max_pages") or page_cfg.get("max_pages") or 1))
    pages = pagination_urls(source.homepage_url, page_cfg)[:max_pages]

    diagnostics: list[dict[str, Any]] = []
    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()
    first_loaded: dict[str, Any] | None = None
    for index, page_url in enumerate(pages):
        try:
            loaded = _load_html_page(client, limiter, page_url, selectors, renderer=renderer)
        except AdapterError as exc:
            if index == 0:
                raise
            diagnostics.append({"url": page_url, "error": str(exc)[:200]})
            break
        if first_loaded is None:
            first_loaded = loaded
        links = extract_links(loaded["page"], loaded["final_url"], selectors, limit=max_items * 3)
        diagnostics.append(
            {
                "url": page_url,
                "links": len(links),
                "render": loaded["render"],
                "encoding": loaded["encoding"],
                "selector_hits": selector_hit_count(loaded["page"], selectors.article_links),
            }
        )
        for href, text in links:
            if href in seen:
                continue
            seen.add(href)
            candidates.append((href, text))

    if not candidates:
        # 可能是单篇文章页：尝试直接提取正文；JS 壳页在渲染不可用时会因正文过短而报错
        if first_loaded is None:
            raise AdapterError("HTML 列表页未解析到可抓取的文章")
        content = extract_content(first_loaded["page"], selectors)
        if len(content) < selectors.min_content_chars and first_loaded["render"] != "playwright":
            rendered = _call_renderer(renderer, source.homepage_url, selectors)
            if rendered:
                first_loaded.update({"page": rendered, "render": "playwright"})
                content = extract_content(rendered, selectors)
        if len(content) < selectors.min_content_chars:
            raise AdapterError("页面可访问但未发现文章链接且正文过短（可能为 JS 渲染页面或结构变化）")
        meta = extract_metadata(first_loaded["page"], selectors)
        return [
            RawItem(
                url=first_loaded["final_url"],
                title=(meta["title"] or getattr(source, "name", None) or "(untitled)")[:500],
                author=meta["author"],
                published_at=meta["published_at"],
                content=content,
                http_status=first_loaded["http_status"],
                raw_meta={
                    "summary": content[:500],
                    "encoding": first_loaded["encoding"],
                    "render": first_loaded["render"],
                    "selector_key": selectors.key,
                    "pages": diagnostics,
                },
            )
        ]

    items = _fetch_details(
        client, limiter, candidates, selectors,
        max_items=max_items, renderer=renderer, render=first_loaded["render"] if first_loaded else "http",
    )
    for item in items:
        item.raw_meta["pages"] = diagnostics
    if not items:
        raise AdapterError("HTML 列表页发现链接但详情页全部抓取失败")
    return items


def fetch_playwright(
    client: httpx.Client,
    source: Any,
    limiter: DomainRateLimiter,
    *,
    max_items: int = 10,
    renderer: Any = None,
) -> list[RawItem]:
    """Playwright 列表页渲染（TD-D07）；浏览器不可用时降级为 `fetch_html` 并标记 fallback。"""
    selectors = selectors_for(source)
    page = _call_renderer(renderer or render_html, source.homepage_url, selectors)
    if not page:
        items = fetch_html(client, source, limiter, max_items=max_items)
        for item in items:
            item.raw_meta["render"] = "fallback_http"
            item.raw_meta["render_note"] = "Playwright 不可用（缺少依赖/浏览器或渲染失败），已降级 HTTP"
        return items
    links = extract_links(page, source.homepage_url, selectors, limit=max_items * 3)
    if not links:
        raise AdapterError("Playwright 渲染后仍未发现文章链接（站点结构变化）")
    items = _fetch_details(
        client, limiter, links, selectors,
        max_items=max_items, renderer=renderer or render_html, render="playwright",
    )
    for item in items:
        item.raw_meta["render"] = "playwright"
        item.raw_meta["selector_key"] = selectors.key
    if not items:
        raise AdapterError("Playwright 列表页发现链接但详情页全部抓取失败")
    return items
