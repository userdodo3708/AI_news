"""外部信号采集（DEVELOPMENT_PLAN §6.2.5）：GitHub stars/forks、Hacker News 点数与评论数。

- 只对已分析文章中能从 URL 识别出 GitHub 仓库 / HN item 的条目采集
- 同一 (article, signal_type) 在 `EXTERNAL_SIGNAL_MIN_INTERVAL_HOURS` 内不重复采集
- 失败逐条记录，不影响其他条目；不写入任何推测值
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.http import make_http_client
from app.db.models import Article, ExternalSignal

logger = logging.getLogger(__name__)

GITHUB_REPO_RE = re.compile(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
HN_ITEM_RE = re.compile(r"news\.ycombinator\.com/item\?id=(\d+)")
GITHUB_API = "https://api.github.com"
HN_API = "https://hacker-news.firebaseio.com/v0/item"
_SKIP_OWNERS = {"topics", "features", "about", "pricing", "login", "signup"}


def github_repo_from_url(url: str | None) -> str | None:
    match = GITHUB_REPO_RE.search(url or "")
    if not match:
        return None
    owner, repo = match.group(1), match.group(2)
    if owner.lower() in _SKIP_OWNERS or not repo:
        return None
    return f"{owner}/{repo.removesuffix('.git')}"


def hn_item_id_from_url(url: str | None) -> int | None:
    match = HN_ITEM_RE.search(url or "")
    return int(match.group(1)) if match else None


def _recent_keys(db: Session, settings: Settings, article_ids: list[int]) -> set[tuple[int, str]]:
    if not article_ids:
        return set()
    cutoff = datetime.now(UTC) - timedelta(hours=settings.external_signal_min_interval_hours)
    rows = db.execute(
        select(ExternalSignal.article_id, ExternalSignal.signal_type).where(
            ExternalSignal.article_id.in_(article_ids), ExternalSignal.captured_at >= cutoff
        )
    ).all()
    return {(int(row[0]), str(row[1])) for row in rows if row[0] is not None}


def capture_external_signals(
    db: Session,
    settings: Settings,
    *,
    limit: int = 50,
    client: httpx.Client | None = None,
    sleep: Any = None,
) -> dict[str, Any]:
    """采集 GitHub / HN 信号并写 `external_signals`；返回计数与失败列表。"""
    articles = db.scalars(
        select(Article)
        .where(
            Article.status.in_(("analyzed", "reviewed")),
            Article.duplicate_of.is_(None),
        )
        .order_by(Article.analyzed_at.desc().nullslast(), Article.id.desc())
        .limit(max(1, limit))
    ).all()
    recent = _recent_keys(db, settings, [int(a.id) for a in articles])
    own_client = client is None
    http = client or make_http_client(GITHUB_API, timeout=settings.external_signal_timeout_seconds)
    github_headers = {"Accept": "application/vnd.github+json", "User-Agent": settings.user_agent}
    if settings.github_token:
        github_headers["Authorization"] = f"Bearer {settings.github_token}"

    github_count = 0
    hn_count = 0
    skipped = 0
    failures: list[dict[str, Any]] = []
    for article in articles:
        repo = github_repo_from_url(article.url)
        if repo and (int(article.id), "github_stars") not in recent:
            try:
                resp = http.get(f"{GITHUB_API}/repos/{repo}", headers=github_headers)
                resp.raise_for_status()
                data = resp.json()
                stars = int(data.get("stargazers_count") or 0)
                forks = int(data.get("forks_count") or 0)
                db.add(ExternalSignal(article_id=int(article.id), signal_type="github_stars", value=stars))
                db.add(ExternalSignal(article_id=int(article.id), signal_type="github_forks", value=forks))
                github_count += 1
            except Exception as exc:  # noqa: BLE001
                failures.append({"article_id": int(article.id), "signal": "github", "error": f"{type(exc).__name__}: {exc}"[:200]})
        elif repo:
            skipped += 1

        item_id = hn_item_id_from_url(article.url)
        if item_id and (int(article.id), "hn_points") not in recent:
            try:
                resp = http.get(f"{HN_API}/{item_id}.json")
                resp.raise_for_status()
                data = resp.json() or {}
                db.add(ExternalSignal(article_id=int(article.id), signal_type="hn_points", value=int(data.get("score") or 0)))
                db.add(
                    ExternalSignal(article_id=int(article.id), signal_type="hn_comments", value=int(data.get("descendants") or 0))
                )
                hn_count += 1
            except Exception as exc:  # noqa: BLE001
                failures.append({"article_id": int(article.id), "signal": "hn", "error": f"{type(exc).__name__}: {exc}"[:200]})
        elif item_id:
            skipped += 1

    db.commit()
    if own_client:
        http.close()
    if sleep is not None:  # 便于测试注入
        sleep(0)
    return {
        "articles_scanned": len(articles),
        "github_captured": github_count,
        "hn_captured": hn_count,
        "skipped_recent": skipped,
        "failures": failures,
    }
