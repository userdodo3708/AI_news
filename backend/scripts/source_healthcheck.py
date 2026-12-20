"""信源上线前健康检查（DEVELOPMENT_PLAN §11.3）。

对每个一期信源依次检查：robots.txt、连通性、抓取方式与解析结果、元数据完整率，输出
ok / degraded / blocked / broken 四种结论，并写出 JSON 报告（供 seed_sources.py --enable-from-report 使用）。

用法：
    python scripts/source_healthcheck.py                     # 全部 15 个
    python scripts/source_healthcheck.py --only arxiv_cs_ai,hacker_news
    python scripts/source_healthcheck.py --output ../../docs/source-health-report.json

依赖：httpx、feedparser（pip install -e ".[dev,collector]" 或 pip install httpx feedparser）。
本脚本只做只读 GET 请求，遵守 robots.txt 与限速。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
from seed_sources import BATCH2_SOURCES, MVP_SOURCES, POLICY_SOURCES  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "docs" / "source-health-report.json"

SEED_TO_SQL = {
    "arxiv_cs_ai": "arXiv cs.AI",
    "arxiv_cs_cl": "arXiv cs.CL",
    "arxiv_cs_lg": "arXiv cs.LG",
    "hf_daily_papers": "Hugging Face Daily Papers",
    "openai_news": "OpenAI News",
    "anthropic_news": "Anthropic News",
    "deepmind_blog": "Google DeepMind Blog",
    "hf_blog": "Hugging Face Blog",
    "github_releases": "GitHub Releases（重点仓库）",
    "github_trending": "GitHub Trending",
    "jiqizhixin": "机器之心",
    "qbitai": "量子位",
    "techcrunch_ai": "TechCrunch AI",
    "hacker_news": "Hacker News",
    "simonwillison": "Simon Willison's Weblog",
}

FEED_TYPES = ("application/rss+xml", "application/atom+xml", "application/rdf+xml")


class _FeedLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "link":
            return
        attr = {k.lower(): (v or "") for k, v in attrs}
        rel = attr.get("rel", "").lower()
        typ = attr.get("type", "").lower()
        href = attr.get("href", "")
        if "alternate" in rel and any(t in typ for t in FEED_TYPES) and href:
            self.links.append(href)


class _TitleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_title = False
        self.title = ""
        self.text_parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = True
        if t in ("script", "style", "noscript"):
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        if t in ("script", "style", "noscript") and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif self._skip_depth == 0:
            stripped = data.strip()
            if stripped:
                self.text_parts.append(stripped)


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


# robots 规则解析与按域名缓存统一由 app.collectors.robots 提供（Collector 共用）
from app.collectors.html_extract import (  # noqa: E402
    extract_links,
    extract_metadata,
    selector_hit_count,
    selectors_for,
    visible_text_length,
)
from app.collectors.robots import RobotsChecker  # noqa: E402
from app.collectors.robots import RobotsRules as _RobotsRules  # noqa: E402, F401


def _coverage(entries: list[dict]) -> dict[str, float]:
    total = len(entries)
    if total == 0:
        return {"title": 0.0, "link": 0.0, "published": 0.0}
    return {
        "title": round(sum(1 for e in entries if e.get("title")) / total, 3),
        "link": round(sum(1 for e in entries if e.get("link")) / total, 3),
        "published": round(sum(1 for e in entries if e.get("published")) / total, 3),
    }


def _parse_feed(content: bytes):
    import feedparser

    parsed = feedparser.parse(content)
    entries = [
        {"title": e.get("title"), "link": e.get("link"), "published": e.get("published") or e.get("updated")}
        for e in parsed.entries
    ]
    return entries, parsed.bozo, getattr(parsed, "bozo_exception", None)


def _discover_feed(client: httpx.Client, homepage_url: str, html_text: str) -> str | None:
    parser = _FeedLinkParser()
    parser.feed(html_text)
    for href in parser.links:
        return urljoin(homepage_url, href)
    # 常见路径兜底：/feed、/rss、/feed.xml（仅作为候选，仍需解析验证）
    for suffix in ("feed", "feed.xml", "rss", "rss.xml", "rss/", "feed/", "index.xml", "atom.xml"):
        candidate = urljoin(homepage_url.rstrip("/") + "/", suffix)
        try:
            resp = client.get(candidate)
            if resp.status_code == 200 and ("<rss" in resp.text[:500].lower() or "<feed" in resp.text[:500].lower()):
                return candidate
        except httpx.HTTPError:
            continue
    return None


def _check_rss(client: httpx.Client, target_url: str) -> dict:
    resp = client.get(target_url, follow_redirects=True)
    result: dict = {"target_url": target_url, "http_status": resp.status_code}
    if resp.status_code != 200:
        return {**result, "ok": False, "problem": f"HTTP {resp.status_code}"}
    try:
        entries, bozo, exc = _parse_feed(resp.content)
    except ImportError:
        return {**result, "ok": False, "problem": "缺少 feedparser 依赖"}
    except Exception as exc:  # noqa: BLE001
        return {**result, "ok": False, "problem": f"解析异常: {exc}"}
    result.update(
        {
            "items": len(entries),
            "latest_published": max((e["published"] for e in entries if e.get("published")), default=None),
            "coverage": _coverage(entries),
            "bozo": bool(bozo),
            "bozo_error": str(exc) if bozo and exc else None,
        }
    )
    if len(entries) == 0:
        return {**result, "ok": False, "problem": "未解析到条目（可能页面结构变化或 feed 不可用）"}
    cov = result["coverage"]
    if cov["title"] < 0.8 or cov["link"] < 0.8:
        return {**result, "ok": True, "degraded": True, "problem": f"元数据覆盖不足: {cov}"}
    return {**result, "ok": True, "degraded": False}


GITHUB_API_BASE = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"


def _check_github_api(client: httpx.Client, src: dict, token: str, max_repos: int = 2) -> tuple[str, dict, str | None]:
    """检查 GitHub REST API 的 releases 接口（GitHub Releases 信源，Q20）。

    - 匿名请求 60 次/小时/IP；配置 GITHUB_TOKEN 后 5000 次/小时
    - 返回 (status, checks, note)
    """
    cfg = src.get("config", {})
    repos: list[str] = cfg.get("repos", [])
    api_base = str(cfg.get("api_base", GITHUB_API_BASE)).rstrip("/")
    per_page = 5
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": GITHUB_API_VERSION}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    checks: dict = {"auth": bool(token), "repos": []}
    if not repos:
        return "broken", checks, "config.repos 为空"

    any_ok = False
    any_rate_limited = False
    any_error = False
    for repo in repos[:max_repos]:  # 抽查前 2 个仓库，控制请求量
        url = f"{api_base}/repos/{repo}/releases?per_page={per_page}"
        entry: dict = {"repo": repo, "url": url}
        try:
            resp: httpx.Response | None = None
            last_exc: httpx.TransportError | None = None
            for attempt in range(2):  # 网络抖动（如连接重置）时重试 1 次
                try:
                    resp = client.get(url, headers=headers, follow_redirects=True)
                    break
                except httpx.TransportError as exc:
                    last_exc = exc
                    if attempt == 0:
                        time.sleep(1.5)
            if resp is None:
                raise last_exc  # type: ignore[misc]
            entry["http_status"] = resp.status_code
            entry["rate_limit"] = {
                "limit": resp.headers.get("x-ratelimit-limit"),
                "remaining": resp.headers.get("x-ratelimit-remaining"),
                "reset": resp.headers.get("x-ratelimit-reset"),
            }
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list):
                    items = [
                        {
                            "title": r.get("name") or r.get("tag_name"),
                            "link": r.get("html_url"),
                            "published": r.get("published_at"),
                        }
                        for r in data
                    ]
                    entry.update({"ok": True, "items": len(items), "coverage": _coverage(items)})
                    any_ok = True
                else:
                    entry.update({"ok": False, "problem": "响应不是列表"})
                    any_error = True
            elif resp.status_code in (403, 429) and resp.headers.get("x-ratelimit-remaining") == "0":
                message = ""
                try:
                    message = str(resp.json().get("message", ""))
                except Exception:  # noqa: BLE001
                    pass
                entry.update(
                    {
                        "ok": False,
                        "rate_limited": True,
                        "problem": f"GitHub API 限流（HTTP {resp.status_code}）：{message}",
                    }
                )
                any_rate_limited = True
            else:
                entry.update({"ok": False, "problem": f"HTTP {resp.status_code}"})
                any_error = True
        except Exception as exc:  # noqa: BLE001
            entry.update({"ok": False, "problem": f"网络/解析错误: {type(exc).__name__}: {exc}"})
            any_error = True
        checks["repos"].append(entry)
        time.sleep(0.5)

    if any_ok and not any_error and not any_rate_limited:
        return "ok", checks, None
    if any_ok:
        return "degraded", checks, "部分仓库检查失败或被限流"
    if any_rate_limited and not token:
        return (
            "broken",
            checks,
            "GitHub API 匿名配额已用尽（60 次/小时/IP）；在 .env 配置 GITHUB_TOKEN（只读即可）后重跑健康检查",
        )
    if any_rate_limited:
        return "degraded", checks, "GitHub API 限流（Token 配额已用尽），稍后重试"
    return "broken", checks, "GitHub API 请求失败"


def check_source(client: httpx.Client, robots: RobotsChecker, src: dict, github_token: str = "") -> dict:
    key = src["key"]
    method = src["fetch_method"]
    result: dict = {
        "key": key,
        "name": SEED_TO_SQL.get(key, src["name"]),
        "fetch_method": method,
        "homepage_url": src["homepage_url"],
        "credibility_tier": src["credibility_tier"],
        "checks": {},
        "discovered_feed_url": None,
        "status": "broken",
    }

    # 1) 确定实际检查的目标 URL
    target_url = src["homepage_url"]
    if method == "github_api":
        # 使用 GitHub 官方 REST API（受 API 条款约束，可配 Token），不再抓取被 github.com robots 禁止的 releases.atom
        status, checks, note = _check_github_api(client, src, github_token)
        result["checks"]["api"] = checks
        result["checks"]["robots"] = {
            "allowed": True,
            "note": "GitHub REST API（受 API 条款约束，配 GITHUB_TOKEN）；原 releases.atom 被 robots 禁止",
        }
        result["status"] = status
        if note:
            result["note"] = note
        return result

    if method == "api":
        # robots 需按实际请求的 API 路径（如 /v0/topstories.json）判定，而非 API 根目录
        target_url = urljoin(src["homepage_url"], "topstories.json")
    robots_ok, robots_note = robots.check(target_url)
    result["checks"]["robots"] = {"allowed": robots_ok, "note": robots_note}
    if not robots_ok:
        result["status"] = "blocked"
        return result

    try:
        if method == "api":
            api_url = urljoin(src["homepage_url"], "topstories.json")
            resp = client.get(api_url, follow_redirects=True)
            data = resp.json() if resp.status_code == 200 else None
            ok = resp.status_code == 200 and isinstance(data, list) and len(data) > 0
            result["checks"]["api"] = {
                "url": api_url,
                "http_status": resp.status_code,
                "items": len(data) if isinstance(data, list) else None,
                "ok": ok,
            }
            result["status"] = "ok" if ok else "broken"

        elif method == "html":
            resp = client.get(src["homepage_url"], follow_redirects=True)
            parser = _TitleParser()
            parser.feed(resp.text)
            text_len = len(" ".join(parser.text_parts))
            title = parser.title.strip()
            source_proxy = SimpleNamespace(
                homepage_url=src["homepage_url"],
                config={**src.get("config", {}), "seed_key": src.get("config", {}).get("seed_key") or src["key"]},
            )
            selectors = selectors_for(source_proxy)
            links = extract_links(resp.text, str(resp.url), selectors, limit=20)
            hits = selector_hit_count(resp.text, selectors.article_links)
            meta = extract_metadata(resp.text, selectors)
            ok = resp.status_code == 200 and bool(title) and text_len >= 500
            degraded = resp.status_code == 200 and bool(title) and text_len < 500
            html_check: dict = {
                "http_status": resp.status_code,
                "title": title[:120],
                "text_length": text_len,
                "visible_text_length": visible_text_length(resp.text),
                "final_url": str(resp.url),
                "ok": ok,
                "structure": {
                    "selector_key": selectors.key,
                    "selector_hits": hits,
                    "article_links": len(links),
                    "render": selectors.render or "http",
                    "sample_titles": [meta["title"]][:1] + [text for _, text in links[:3] if text],
                    "has_published": bool(meta["published_at"]),
                    "has_author": bool(meta["author"]),
                },
            }
            result["checks"]["html"] = html_check
            if resp.status_code == 200 and selectors.article_links and hits == 0:
                result["status"] = "degraded"
                html_check["problem"] = "站点选择器未命中（可能改版）；已降级为通用启发式，请更新选择器"
            elif ok:
                result["status"] = "ok"
            elif degraded:
                result["status"] = "degraded"
                html_check["problem"] = "页面可访问但正文过短，可能为 JS 渲染页面或结构变化（可配置 render=playwright）"
            else:
                result["status"] = "broken"
                if resp.status_code == 200:
                    html_check["problem"] = "未提取到标题（可能需 Playwright 渲染或站点结构变化）"

        elif method == "playwright":
            from app.collectors.render import RenderUnavailable, render_html

            source_proxy = SimpleNamespace(
                homepage_url=src["homepage_url"],
                config={**src.get("config", {}), "seed_key": src.get("config", {}).get("seed_key") or src["key"]},
            )
            selectors = selectors_for(source_proxy)
            try:
                page = render_html(
                    src["homepage_url"],
                    wait_selector=selectors.render_wait or None,
                    user_agent=client.headers.get("user-agent"),
                )
            except RenderUnavailable as exc:
                result["checks"]["playwright"] = {"ok": False, "problem": str(exc)[:300]}
                result["status"] = "degraded"
                result["note"] = "Playwright 不可用（缺依赖/浏览器或渲染失败）：实际采集会降级 HTTP，建议先安装浏览器"
                return result
            links = extract_links(page, src["homepage_url"], selectors, limit=20)
            result["checks"]["playwright"] = {
                "ok": bool(links),
                "links": len(links),
                "selector_hits": selector_hit_count(page, selectors.article_links),
                "render": "playwright",
            }
            result["status"] = "ok" if links else "degraded"
            if not links:
                result["note"] = "渲染成功但未发现文章链接：请校准站点选择器"

        elif method == "rss":
            feed_url = src.get("feed_url")
            feed_candidates: list[str] = []
            if feed_url:
                feed_candidates.append(feed_url)
            elif src.get("config", {}).get("feed_is_entry"):
                feed_candidates.append(src["homepage_url"])
            else:
                # 先取首页并发现 <link rel="alternate"> feed
                home_resp = client.get(src["homepage_url"], follow_redirects=True)
                result["checks"]["homepage_http_status"] = home_resp.status_code
                if home_resp.status_code == 200:
                    discovered = _discover_feed(client, str(home_resp.url), home_resp.text)
                    if discovered:
                        feed_candidates.append(discovered)
                # 页面本身可能就是 feed（例如直接给出 rss 地址）
                ctype = home_resp.headers.get("content-type", "").lower()
                if home_resp.status_code == 200 and ("xml" in ctype or "rss" in ctype or "atom" in ctype):
                    feed_candidates.insert(0, src["homepage_url"])

            if not feed_candidates:
                result["checks"]["rss"] = {"ok": False, "problem": "首页未发现 RSS/Atom 链接"}
                fallback = src.get("config", {}).get("fallback_fetch_method")
                result["status"] = "degraded" if fallback else "broken"
                if fallback:
                    result["note"] = f"未发现 feed，实际可走 fallback={fallback}（需人工确认后调整 fetch_method）"
                return result

            target = feed_candidates[0]
            feed_robots_ok, feed_robots_note = robots.check(target)
            result["checks"]["feed_robots"] = {"allowed": feed_robots_ok, "note": feed_robots_note}
            if not feed_robots_ok:
                result["status"] = "blocked"
                return result
            rss_check = _check_rss(client, target)
            result["checks"]["rss"] = rss_check
            result["discovered_feed_url"] = target
            if rss_check.get("ok") and rss_check.get("degraded"):
                result["status"] = "degraded"
            elif rss_check.get("ok"):
                result["status"] = "ok"
            else:
                fallback = src.get("config", {}).get("fallback_fetch_method")
                result["status"] = "broken"
                if fallback:
                    result["note"] = f"feed 不可用，可考虑 fallback={fallback}"
        else:
            result["status"] = "degraded"
            result["note"] = f"fetch_method={method} 暂未由健康检查脚本覆盖"
    except httpx.HTTPError as exc:
        result["checks"]["error"] = f"网络错误: {type(exc).__name__}: {exc}"
        result["status"] = "broken"
    except Exception as exc:  # noqa: BLE001
        result["checks"]["error"] = f"{type(exc).__name__}: {exc}"
        result["status"] = "broken"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Radar source health check")
    parser.add_argument("--only", default="", help="逗号分隔的 seed key，只检查这些信源")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="JSON 报告输出路径")
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--interval", type=float, default=1.0, help="相邻请求间隔（秒），按域名限速下限")
    parser.add_argument("--user-agent", default="AIRadarBot/0.1 (+contact-pending)")
    parser.add_argument(
        "--github-token",
        default=os.environ.get("GITHUB_TOKEN", ""),
        help="GitHub API Token（默认读取环境变量 GITHUB_TOKEN；匿名仅 60 次/小时/IP）",
    )
    parser.add_argument(
        "--include-policy",
        action="store_true",
        help="同时检查三期政策/监管信源（seed_sources.POLICY_SOURCES）",
    )
    parser.add_argument(
        "--include-batch2",
        action="store_true",
        help="同时检查第四批扩展信源（seed_sources.BATCH2_SOURCES）",
    )
    args = parser.parse_args()

    only = {k.strip() for k in args.only.split(",") if k.strip()}
    catalog = [
        *MVP_SOURCES,
        *(POLICY_SOURCES if args.include_policy else []),
        *(BATCH2_SOURCES if args.include_batch2 else []),
    ]
    sources = [s for s in catalog if not only or s["key"] in only]
    if not sources:
        print(f"ERROR: --only 未匹配到任何信源: {args.only}", file=sys.stderr)
        return 2

    results: list[dict] = []
    headers = {"User-Agent": args.user_agent, "Accept": "*/*"}
    with httpx.Client(timeout=args.timeout, headers=headers) as client:
        robots = RobotsChecker(client, args.user_agent)
        for i, src in enumerate(sources):
            if i > 0:
                time.sleep(args.interval)
            try:
                res = check_source(client, robots, src, github_token=args.github_token)
            except Exception as exc:  # noqa: BLE001
                res = {
                    "key": src["key"],
                    "name": SEED_TO_SQL.get(src["key"], src["name"]),
                    "status": "broken",
                    "error": str(exc),
                }
            results.append(res)
            print(f"{res['status'].upper():<9} {res['key']:<18} {res.get('note') or _short_reason(res)}")

    previous = _load_previous(Path(args.output))
    structure_changed = apply_structure_diff(results, previous) if previous else []
    if structure_changed:
        print(f"\n⚠️ 疑似站点结构变化（已降级）：{', '.join(structure_changed)}")

    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "user_agent": args.user_agent,
        "summary": {s: sum(1 for r in results if r["status"] == s) for s in ("ok", "degraded", "blocked", "broken")},
        "structure_changed": structure_changed,
        "results": results,
    }
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n汇总: {report['summary']}  → 报告已写入 {out_path}")
    return 0


def _short_reason(res: dict) -> str:
    checks = res.get("checks", {})
    for key in ("rss", "html", "api", "error"):
        c = checks.get(key)
        if isinstance(c, dict):
            return str(c.get("problem") or (f"HTTP {c.get('http_status')}" if c.get("http_status") else "") or "")
    return ""


def _structure_signature(res: dict) -> dict:
    """提取可用于结构变化对比的指纹（列表页链接数/选择器命中数，RSS 条目数）。"""
    checks = res.get("checks") or {}
    structure = (checks.get("html") or {}).get("structure") or {}
    if structure:
        return {"links": structure.get("article_links"), "selector_hits": structure.get("selector_hits")}
    rss = checks.get("rss") or {}
    if rss:
        return {"items": rss.get("items"), "title_coverage": (rss.get("coverage") or {}).get("title")}
    return {}


def apply_structure_diff(results: list[dict], previous: dict) -> list[str]:
    """与上一次报告对比结构指纹；列表页链接从有到无视为疑似改版，降级并告警。"""
    old = {item.get("key"): item for item in previous.get("results", []) if isinstance(item, dict)}
    changed: list[str] = []
    for item in results:
        prior = old.get(item.get("key"))
        if not prior:
            continue
        before = _structure_signature(prior)
        after = _structure_signature(item)
        if not before or not after:
            continue
        before_links = before.get("links") if "links" in before else before.get("items")
        after_links = after.get("links") if "links" in after else after.get("items")
        if isinstance(before_links, int) and before_links > 0 and after_links == 0:
            item["status"] = "degraded"
            item["structure_changed"] = True
            item["note"] = f"疑似站点结构变化：文章数 {before_links} → 0（请更新站点选择器）"
            changed.append(str(item.get("key")))
    return changed


def _load_previous(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


if __name__ == "__main__":
    raise SystemExit(main())
