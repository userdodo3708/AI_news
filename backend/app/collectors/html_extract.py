"""HTML 解析工具（TD-17 / TD-D07 / TD-D25）：编码兜底、站点选择器、元数据与分页。

设计要点：
- 站点选择器支持 CSS（常用子集，内部转 XPath）与显式 XPath 两种写法；未配置时走通用启发式。
- 编码：优先响应头 charset → `<meta charset>` → charset_normalizer 探测 → UTF-8 replace，
  并对 gb2312/gbk 统一提升为 gb18030（政策类中文站点常见）。
- 元数据：站点选择器 → OpenGraph/Twitter meta → JSON-LD → `<time datetime>`，缺失不阻塞采集。
- 分页：支持 query（`?page=2`）、path（`index_2.htm`）与 template 三种模式，默认只抓第一页。

本模块只做纯解析，不做网络请求，便于离线单测（每个信源一份最小验收样本）。
"""

from __future__ import annotations

import html as html_lib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

# 通用列表页噪声路径（登录、条款、标签页等）
HTML_SKIP_PARTS = (
    "login", "signup", "sign-up", "register", "privacy", "terms", "contact", "subscribe",
    "pricing", "careers", "cookie", "legal", "tag/", "/tag", "category", "author", "about",
)

_META_CHARSET_RE = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([a-zA-Z0-9_\-]+)", re.I)
_ANCHOR_RE = re.compile(r"(?is)<a\b([^>]*)>(.*?)</a>")
_HREF_RE = re.compile(r"(?is)href\s*=\s*[\"']([^\"']+)[\"']")
_SCRIPT_STYLE_RE = re.compile(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>")
_TAG_RE = re.compile(r"(?s)<[^>]+>")
_SIMPLE_CSS_RE = re.compile(r"^(?P<tag>[a-zA-Z][\w-]*|\*)?(?P<rest>(?:[.#][\w-]+|\[[^\]]+\])*)$")
_ATTR_PART_RE = re.compile(r"\[([^\]]+)\]")
_ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+)?(?:Z|[+-]\d{2}:?\d{2})?$")

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y年%m月%d日",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
)


# ------------------------------------------------------------------ 编码
def normalize_charset(charset: str | None) -> str | None:
    if not charset:
        return None
    value = charset.strip().strip("\"'").lower()
    aliases = {
        "gb2312": "gb18030",
        "gbk": "gb18030",
        "gb_2312-80": "gb18030",
        "x-gbk": "gb18030",
        "utf8": "utf-8",
        "iso-8859-1": "cp1252",  # 多为站点声明缺失，cp1252 比 latin-1 更贴近实际
    }
    return aliases.get(value, value)


def header_charset(content_type: str | None) -> str | None:
    if not content_type:
        return None
    m = re.search(r"charset\s*=\s*([\w\-]+)", content_type, re.I)
    return normalize_charset(m.group(1)) if m else None


def decode_body(content: bytes, content_type: str | None = None) -> tuple[str, str]:
    """解码 HTML 字节流，返回 (文本, 实际使用的编码)。"""
    raw = content or b""
    explicit = header_charset(content_type)
    meta = _META_CHARSET_RE.search(raw[:8192])
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    if meta:
        candidates.append(normalize_charset(meta.group(1).decode("ascii", "ignore")) or "")
    if raw.startswith(b"\xef\xbb\xbf"):
        candidates.insert(0, "utf-8-sig")
    for charset in (c for c in candidates if c):
        try:
            return raw.decode(charset), charset
        except (LookupError, UnicodeDecodeError):
            continue
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None and best.encoding:
            try:
                return raw.decode(best.encoding), best.encoding
            except (LookupError, UnicodeDecodeError):
                pass
    except Exception:  # noqa: BLE001  缺少 charset_normalizer 时继续降级
        pass
    return raw.decode("utf-8", errors="replace"), "utf-8(replace)"


# ------------------------------------------------------------------ 文本
def strip_html(text: str) -> str:
    cleaned = _SCRIPT_STYLE_RE.sub(" ", text or "")
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html_lib.unescape(cleaned)
    return " ".join(cleaned.split())


def visible_text_length(page: str) -> int:
    return len(strip_html(page))


# ------------------------------------------------------------------ 选择器
@dataclass(frozen=True)
class SiteSelectors:
    """站点级解析配置；空字符串表示使用通用启发式。"""

    key: str = ""
    article_links: str = ""  # CSS 或 xpath:...；多个用 || 分隔，按顺序尝试
    link_include: str = ""  # 正则（匹配 path?query）
    link_exclude: str = ""
    title: str = ""
    content: str = ""
    author: str = ""
    published: str = ""
    title_strip: str = ""  # 标题尾部噪声正则（站点名等）
    render: str = ""  # "" / auto / playwright
    render_wait: str = ""
    min_content_chars: int = 200
    pagination: dict[str, Any] = field(default_factory=dict)


def _as_selectors(raw: dict[str, Any], *, key: str = "") -> SiteSelectors:
    if isinstance(raw, SiteSelectors):
        return raw
    data = dict(raw or {})
    return SiteSelectors(
        key=str(data.get("key") or key),
        article_links=str(data.get("article_links") or ""),
        link_include=str(data.get("link_include") or ""),
        link_exclude=str(data.get("link_exclude") or ""),
        title=str(data.get("title") or ""),
        content=str(data.get("content") or ""),
        author=str(data.get("author") or ""),
        published=str(data.get("published") or ""),
        title_strip=str(data.get("title_strip") or ""),
        render=str(data.get("render") or ""),
        render_wait=str(data.get("render_wait") or ""),
        min_content_chars=int(data.get("min_content_chars") or 200),
        pagination=dict(data.get("pagination") or {}),
    )


# 内置站点配置：键为 seed_sources 的 key 或域名；只写经过样本验证/保守的选择器。
SITE_SELECTORS: dict[str, SiteSelectors] = {
    "github_trending": _as_selectors(
        {
            "key": "github_trending",
            "article_links": "article h2 a[href] || .Box-row h2 a[href]",
            "link_include": r"^/[^/]+/[^/]+/?$",
            "link_exclude": r"/(topics|login|signup|sponsors|features|collections|marketplace)/",
            "title": "h1 strong a || h1",
            "content": "article || main",
        }
    ),
    "jiqizhixin": _as_selectors(
        {
            "key": "jiqizhixin",
            "article_links": "a[href*='/articles/']",
            "link_include": r"^/articles/[0-9a-zA-Z_-]+",
            "title": "h1",
            "content": ".article-content || article || main",
            # 静态 HTML 为 JS 壳页：优先渲染，渲染不可用时按通用启发式降级（并由健康检查告警）
            "render": "auto",
            "render_wait": "article, .article-content",
        }
    ),
    "anthropic_news": _as_selectors(
        {
            "key": "anthropic_news",
            "article_links": "a[href^='/news/']",
            "link_include": r"^/news/[^/]+/?$",
            "title": "h1",
            "content": "article || main",
            "published": "time[datetime]",
        }
    ),
    "hf_daily_papers": _as_selectors(
        {
            "key": "hf_daily_papers",
            "article_links": "a[href^='/papers/']",
            "link_include": r"^/papers/\d",
            "link_exclude": r"/papers/(date|month|week)",
            "title": "h1",
            "content": ".paper-content || article || main",
        }
    ),
    "eu_ai_act": _as_selectors(
        {
            "key": "eu_ai_act",
            "article_links": "main a[href] || article a[href]",
            "link_include": r"^/(the-act|news|resources|analysis)/",
            "link_exclude": r"^/(the-act/?$|news/?$|resources/?$)",
            "title": "h1",
            "content": "article || main",
            "render": "auto",
            "pagination": {"mode": "query", "param": "paged", "start": 1, "max_pages": 2},
        }
    ),
    "nist_ai": _as_selectors(
        {
            "key": "nist_ai",
            "article_links": "a[href^='/news-events/news/'] || a[href*='/news-events/']",
            "link_include": r"^/news-events/(news|updates|media-advisories)/",
            "title": "h1",
            "content": "article || main || .nist-body",
            "title_strip": r"\s*\|\s*NIST\s*$",
            "pagination": {"mode": "query", "param": "page", "start": 1, "max_pages": 2},
        }
    ),
    "cac_gov_cn": _as_selectors(
        {
            "key": "cac_gov_cn",
            "article_links": "a[href$='.htm']",
            "link_include": r"^/\d{4}-\d{2}/\d{2}/c_\d+\.htm$",
            "title": ".article-title || .title || h1",
            "content": ".article || .content || #content || article",
            "title_strip": r"\s*[-_—]\s*(国家互联网信息办公室|中国网信网)\s*$",
            # 列表页分页形如 index_1.htm / index_2.htm
            "pagination": {"mode": "path", "pattern": "index_{page}.htm", "start": 1, "max_pages": 2},
        }
    ),
    "qbitai": _as_selectors(
        {
            "key": "qbitai",
            "article_links": "a[href*='qbitai.com/20']",
            "link_include": r"^/20\d{2}/\d{2}/",
            "title": "h1",
            "content": "article || .article-content || main",
            "title_strip": r"\s*\|\s*量子位\s*$",
        }
    ),
    "techcrunch_ai": _as_selectors(
        {
            "key": "techcrunch_ai",
            "article_links": "a[href*='/202']",
            "link_include": r"^/20\d{2}/\d{2}/\d{2}/",
            "title": "h1",
            "content": "article || main",
        }
    ),
    "openai_news": _as_selectors(
        {
            "key": "openai_news",
            "article_links": "a[href^='/news/'] || a[href^='/index/']",
            "link_include": r"^/(news|index)/[^/]+",
            "title": "h1",
            "content": "article || main",
        }
    ),
    "deepmind_blog": _as_selectors(
        {
            "key": "deepmind_blog",
            "article_links": "a[href*='/discover/blog/']",
            "link_include": r"^/discover/blog/[^/]+",
            "title": "h1",
            "content": "article || main",
        }
    ),
    "hf_blog": _as_selectors(
        {
            "key": "hf_blog",
            "article_links": "a[href^='/blog/']",
            "link_include": r"^/blog/[^/]+/?$",
            "link_exclude": r"/blog/(assets|category)",
            "title": "h1",
            "content": "article || main",
        }
    ),
    "simonwillison": _as_selectors(
        {
            "key": "simonwillison",
            "article_links": "a[href*='simonwillison.net/20']",
            "link_include": r"^/20\d{2}/",
            "title": "h1",
            "content": ".entry || article || main",
            "title_strip": r"\s*\|\s*Simon Willison.*$",
        }
    ),
}


def selectors_for(source: Any) -> SiteSelectors:
    """按 seed_key → 域名 → 通用 的顺序解析信源选择器；config.selectors 可覆盖内置配置。"""
    cfg = getattr(source, "config", None) or {}
    key = str(cfg.get("seed_key") or "").strip()
    homepage = str(getattr(source, "homepage_url", "") or "")
    host = urlsplit(homepage).netloc.lower()
    base: SiteSelectors | None = None
    if key and key in SITE_SELECTORS:
        base = SITE_SELECTORS[key]
    else:
        for site_key, selectors in SITE_SELECTORS.items():
            if site_key and site_key in host:
                base = selectors
                break
    override = cfg.get("selectors")
    if isinstance(override, dict) and override:
        merged = {}
        if base is not None:
            merged = {
                "key": base.key,
                "article_links": base.article_links,
                "link_include": base.link_include,
                "link_exclude": base.link_exclude,
                "title": base.title,
                "content": base.content,
                "author": base.author,
                "published": base.published,
                "title_strip": base.title_strip,
                "render": base.render,
                "render_wait": base.render_wait,
                "min_content_chars": base.min_content_chars,
                "pagination": base.pagination,
            }
        merged.update(override)
        return _as_selectors(merged, key=key or (base.key if base else ""))
    return base or SiteSelectors(key=key)


# ------------------------------------------------------------------ CSS → XPath
def css_to_xpath(selector: str) -> str:
    """把常用 CSS 子集转为 XPath（标签、#id、.class、[attr]、后代组合）。"""
    selector = (selector or "").strip()
    if not selector:
        return ""
    steps: list[str] = []
    for part in selector.split():
        match = _SIMPLE_CSS_RE.match(part)
        if not match:
            raise ValueError(f"不支持的 CSS 选择器片段: {part!r}")
        tag = match.group("tag") or "*"
        rest = match.group("rest") or ""
        predicates: list[str] = []
        for token in re.findall(r"[.#][\w-]+|\[[^\]]+\]", rest):
            if token.startswith("."):
                predicates.append(f"contains(concat(' ', normalize-space(@class), ' '), ' {token[1:]} ')")
            elif token.startswith("#"):
                predicates.append(f"@id='{token[1:]}'")
            else:
                attr = token[1:-1].strip()
                m = re.match(r"([\w-:]+)\s*(?:([*^$]?=)\s*['\"]?([^'\"]*)['\"]?)?$", attr)
                if not m:
                    raise ValueError(f"不支持的属性选择器: {token!r}")
                name, op, value = m.group(1), m.group(2), (m.group(3) or "")
                if not op:
                    predicates.append(f"@{name}")
                elif op == "=":
                    predicates.append(f"@{name}='{value}'")
                elif op == "*=":
                    predicates.append(f"contains(@{name}, '{value}')")
                elif op == "^=":
                    predicates.append(f"starts-with(@{name}, '{value}')")
                elif op == "$=":
                    predicates.append(f"substring(@{name}, string-length(@{name}) - {max(len(value) - 1, 0)}) = '{value}'")
        steps.append(tag if not predicates else f"{tag}[{' and '.join(predicates)}]")
    return "//" + "/".join(steps)


def _xpath_for(selector: str) -> str:
    selector = selector.strip()
    if selector.lower().startswith("xpath:"):
        return selector.split(":", 1)[1].strip()
    if selector.startswith("//") or selector.startswith("/"):
        return selector
    return css_to_xpath(selector)


def _parse_lxml(page: str):  # noqa: ANN202
    try:
        from lxml import html as lxml_html

        return lxml_html.fromstring(page)
    except Exception:  # noqa: BLE001  lxml 缺失或页面畸形时降级
        return None


def _node_text(node: Any) -> str:
    try:
        return " ".join(node.text_content().split())
    except Exception:  # noqa: BLE001
        return ""


def _first_node(page: str, selector: str) -> str:
    if not selector:
        return ""
    for alternative in selector.split("||"):
        alternative = alternative.strip()
        if not alternative:
            continue
        root = _parse_lxml(page)
        if root is None:
            return ""
        try:
            nodes = root.xpath(_xpath_for(alternative))
        except Exception:  # noqa: BLE001  非法选择器不阻塞采集
            continue
        for node in nodes:
            text = _node_text(node)
            if text:
                return text
    return ""


# ------------------------------------------------------------------ 链接
def _attr_map(attr_text: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in re.finditer(r"([\w:-]+)\s*=\s*[\"']([^\"']*)[\"']", attr_text or ""):
        attrs[match.group(1).lower()] = match.group(2)
    return attrs


def extract_links(page: str, base_url: str, selectors: SiteSelectors, *, limit: int = 50) -> list[tuple[str, str]]:
    """提取列表页文章链接：站点选择器 → 通用 `<a>` 扫描；返回 [(绝对 URL, 锚文本)]。"""
    host = urlsplit(base_url).netloc.lower()
    base_path = urlsplit(base_url).path.rstrip("/") or "/"
    include = re.compile(selectors.link_include) if selectors.link_include else None
    exclude = re.compile(selectors.link_exclude) if selectors.link_exclude else None

    raw: list[tuple[str, str]] = []
    root = _parse_lxml(page)
    if root is not None and selectors.article_links:
        for alternative in selectors.article_links.split("||"):
            alternative = alternative.strip()
            if not alternative:
                continue
            try:
                nodes = root.xpath(_xpath_for(alternative))
            except Exception:  # noqa: BLE001
                continue
            for node in nodes:
                if getattr(node, "tag", None) == "a":
                    href, text = node.get("href"), _node_text(node)
                else:
                    anchors = node.xpath(".//a[@href]") or []
                    if not anchors:
                        continue
                    href, text = anchors[0].get("href"), _node_text(anchors[0])
                if href:
                    raw.append((href, text))
            if raw:
                break
    if not raw:
        for match in _ANCHOR_RE.finditer(page or ""):
            href_match = _HREF_RE.search(match.group(1) or "")
            if href_match:
                raw.append((href_match.group(1), strip_html(match.group(2) or "")))

    results: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, text in raw:
        abs_url = urljoin(base_url, html_lib.unescape(href)).split("#", 1)[0]
        parts = urlsplit(abs_url)
        if parts.scheme not in ("http", "https") or parts.netloc.lower() != host:
            continue
        path = parts.path.rstrip("/") or "/"
        if path == base_path:
            continue
        target = path + (f"?{parts.query}" if parts.query else "")
        lowered = target.lower()
        if any(skip in lowered for skip in HTML_SKIP_PARTS):
            continue
        if include is not None and not include.search(target):
            continue
        if exclude is not None and exclude.search(target):
            continue
        if abs_url in seen:
            continue
        seen.add(abs_url)
        results.append((abs_url, " ".join((text or "").split())))
        if len(results) >= limit:
            break
    return results


def selector_hit_count(page: str, selector: str) -> int:
    if not selector:
        return 0
    root = _parse_lxml(page)
    if root is None:
        return 0
    try:
        return len(root.xpath(_xpath_for(selector.split("||")[0].strip())))
    except Exception:  # noqa: BLE001
        return 0


# ------------------------------------------------------------------ 元数据
def _meta_map(page: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for match in re.finditer(r"(?is)<meta\b([^>]+)>", page or ""):
        attrs = _attr_map(match.group(1))
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        content = attrs.get("content")
        if key and content and key not in result:
            result[key] = html_lib.unescape(content).strip()
    return result


def parse_datetime_value(value: str | None) -> datetime | None:
    """解析常见的发布/更新时间表示；失败返回 None（不阻塞采集）。"""
    if not value:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    if _ISO8601_RE.match(text):
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).astimezone(UTC)
        except ValueError:
            pass
    try:
        parsed = parsedate_to_datetime(text)
        if parsed is not None:
            return (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).astimezone(UTC)
    except (TypeError, ValueError):
        pass
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.replace(tzinfo=UTC)
        except ValueError:
            continue
    m = re.match(r"^(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=UTC)
        except ValueError:
            return None
    return None


def _json_ld(page: str) -> dict[str, Any]:
    for match in re.finditer(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page or ""):
        try:
            data = json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and any(k in item for k in ("headline", "datePublished", "author")):
                return item
    return {}


def _clean_title(title: str, selectors: SiteSelectors) -> str:
    value = " ".join((title or "").split())
    if selectors.title_strip:
        try:
            value = re.sub(selectors.title_strip, "", value).strip()
        except re.error:
            pass
    return value


def extract_metadata(page: str, selectors: SiteSelectors) -> dict[str, Any]:
    """抽取标题/作者/发布时间（依次尝试站点选择器、meta、JSON-LD），返回缺失即空。"""
    meta = _meta_map(page)
    ld = _json_ld(page)
    title = _first_node(page, selectors.title)
    if not title:
        title = meta.get("og:title") or meta.get("twitter:title") or ""
    if not title:
        m = re.search(r"(?is)<title[^>]*>(.*?)</title>", page or "")
        title = html_lib.unescape(m.group(1)) if m else ""
    if not title:
        title = str(ld.get("headline") or "")
    title = _clean_title(strip_html(title), selectors)

    published_raw = _first_node(page, selectors.published)
    if not published_raw:
        published_raw = (
            meta.get("article:published_time")
            or meta.get("datepublished")
            or meta.get("date")
            or meta.get("pubdate")
        )
    if not published_raw:
        m = re.search(r"(?is)<time[^>]+datetime=[\"']([^\"']+)[\"']", page or "")
        published_raw = m.group(1) if m else ""
    if not published_raw:
        published_raw = str(ld.get("datePublished") or "")
    author = _first_node(page, selectors.author) or meta.get("author") or ""
    if not author:
        ld_author = ld.get("author")
        if isinstance(ld_author, dict):
            author = str(ld_author.get("name") or "")
        elif isinstance(ld_author, list) and ld_author and isinstance(ld_author[0], dict):
            author = str(ld_author[0].get("name") or "")
        elif isinstance(ld_author, str):
            author = ld_author
    return {
        "title": title,
        "author": " ".join(str(author).split())[:200] or None,
        "published_at": parse_datetime_value(str(published_raw) if published_raw else None),
    }


# ------------------------------------------------------------------ 正文
def extract_content(page: str, selectors: SiteSelectors) -> str:
    """正文：站点选择器 → trafilatura → 通用去标签。"""
    for alternative in (selectors.content or "").split("||"):
        alternative = alternative.strip()
        if not alternative:
            continue
        text = _first_node(page, alternative)
        if len(text) >= selectors.min_content_chars:
            return text
    try:
        import trafilatura

        extracted = trafilatura.extract(page, include_comments=False, include_tables=False)
        if extracted:
            return " ".join(extracted.split())
    except Exception:  # noqa: BLE001  未安装或解析失败时降级
        pass
    return strip_html(page)[:8000]


# ------------------------------------------------------------------ 分页
def pagination_urls(base_url: str, config: dict[str, Any] | None) -> list[str]:
    """按配置生成列表页 URL（含首页），默认只返回首页。"""
    cfg = config or {}
    max_pages = max(1, int(cfg.get("max_pages") or 1))
    start = int(cfg.get("start") or 1)
    mode = str(cfg.get("mode") or "").strip().lower()
    urls: list[str] = [base_url]
    if max_pages <= 1 or not mode:
        return urls
    for page_no in range(start, start + max_pages - 1):
        if mode == "query":
            param = str(cfg.get("param") or "page")
            parts = urlsplit(base_url)
            query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != param]
            query.append((param, str(page_no)))
            urls.append(urlunsplit(parts._replace(query=urlencode(query))))
        elif mode == "path":
            pattern = str(cfg.get("pattern") or "index_{page}.htm")
            parts = urlsplit(base_url)
            directory = parts.path.rsplit("/", 1)[0] if "/" in parts.path.strip("/") else ""
            candidate = f"{directory}/{pattern.format(page=page_no)}" if directory else f"/{pattern.format(page=page_no)}"
            urls.append(urlunsplit(parts._replace(path=candidate, query="", fragment="")))
        elif mode == "template":
            template = str(cfg.get("url_template") or "")
            if "{page}" in template:
                urls.append(template.format(page=page_no))
        else:
            break
    # 去重且保持顺序
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique
