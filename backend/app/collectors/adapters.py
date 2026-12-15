"""信源适配器：rss（feedparser）/ html（trafilatura）/ github_api（GitHub REST）/ api。

每个适配器返回 List[RawItem]；失败抛出 AdapterError（由 Collector 服务记录到 crawl_runs 与 sources）。
"""

from __future__ import annotations

import calendar
import html
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from app.collectors.ratelimit import DomainRateLimiter

FEED_TYPES = ("application/rss+xml", "application/atom+xml", "application/rdf+xml")
FEED_SUFFIXES = ("feed", "feed.xml", "rss", "rss.xml")
HTML_SKIP_PARTS = (
    "login", "signup", "sign-up", "register", "privacy", "terms", "contact", "subscribe",
    "pricing", "careers", "cookie", "legal", "tag/", "/tag", "category", "author", "about",
)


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
def _strip_html(text: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", text)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return " ".join(cleaned.split())


def _extract_title(page: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", page)
    return html.unescape(" ".join(m.group(1).split())) if m else ""


def _extract_article(page: str) -> str:
    """优先 trafilatura 提取正文；未安装时退化为简单去标签。"""
    try:
        import trafilatura

        extracted = trafilatura.extract(page, include_comments=False, include_tables=False)
        if extracted:
            return " ".join(extracted.split())
    except Exception:  # noqa: BLE001
        pass
    return _strip_html(page)[:8000]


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


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.anchors: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr = {k.lower(): (v or "") for k, v in attrs}
            self._href = attr.get("href") or None
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, " ".join("".join(self._text).split())))
            self._href = None
            self._text = []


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
def fetch_html(
    client: httpx.Client, source: Any, limiter: DomainRateLimiter, *, max_items: int = 10
) -> list[RawItem]:
    page_url = source.homepage_url
    limiter.wait(page_url)
    try:
        resp = client.get(page_url, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise AdapterError(f"HTML 请求失败: {type(exc).__name__}") from None
    if resp.status_code != 200:
        raise AdapterError(f"HTML HTTP {resp.status_code}: {page_url}")
    base_url = str(resp.url)
    host = urlsplit(base_url).netloc.lower()
    base_path = urlsplit(base_url).path.rstrip("/") or "/"

    parser = _AnchorParser()
    parser.feed(resp.text)
    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, text in parser.anchors:
        abs_url = urljoin(base_url, href).split("#", 1)[0]
        parts = urlsplit(abs_url)
        if parts.scheme not in ("http", "https") or parts.netloc.lower() != host:
            continue
        path = parts.path.rstrip("/") or "/"
        if path == base_path:
            continue
        lowered = path.lower()
        if any(skip in lowered for skip in HTML_SKIP_PARTS):
            continue
        if abs_url in seen:
            continue
        seen.add(abs_url)
        candidates.append((abs_url, text))

    if not candidates:
        # 可能是单篇文章页：尝试直接提取正文；JS 壳页会因正文过短而报错
        text = _extract_article(resp.text)
        if len(text) < 200:
            raise AdapterError("页面可访问但未发现文章链接且正文过短（可能为 JS 渲染页面或结构变化）")
        return [
            RawItem(
                url=base_url,
                title=_extract_title(resp.text) or source.name,
                content=text,
                http_status=resp.status_code,
                raw_meta={"summary": text[:500]},
            )
        ]

    items: list[RawItem] = []
    for href, anchor_text in candidates[:max_items]:
        limiter.wait(href)
        try:
            detail = client.get(href, follow_redirects=True)
        except httpx.HTTPError:
            continue
        if detail.status_code != 200:
            continue
        title = _extract_title(detail.text) or anchor_text or "(untitled)"
        content = _extract_article(detail.text)
        items.append(
            RawItem(
                url=href,
                title=title,
                content=content or None,
                http_status=detail.status_code,
                raw_meta={"summary": (content or anchor_text)[:500]},
            )
        )
        if len(items) >= max_items:
            break
    if not items:
        raise AdapterError("HTML 列表页未解析到可抓取的文章")
    return items
