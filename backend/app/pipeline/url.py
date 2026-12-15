"""URL 规范化与一级去重哈希（DEVELOPMENT_PLAN §6.2.2 / §6.3）。

规则：
- 小写 scheme 与 host，去掉默认端口
- 统一使用 https（计划 6.2.2：统一协议）
- 去 fragment、去末尾斜杠（根路径除外）
- 去追踪参数（utm_*、fbclid、gclid、mc_cid、mc_eid、igshid、ref、ref_src、spm）
- 其余查询参数按 key/value 排序，保证同一资源得到同一规范化 URL
"""

from __future__ import annotations

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAM_PREFIXES = ("utm_",)
TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "ref",
    "ref_src",
    "ref_url",
    "spm",
    "yclid",
    "_hsenc",
    "_hsmi",
}


def _is_tracking_param(key: str) -> bool:
    lowered = key.lower()
    return lowered in TRACKING_PARAMS or any(lowered.startswith(p) for p in TRACKING_PARAM_PREFIXES)


def canonicalize_url(url: str) -> str:
    """返回规范化后的 URL；输入非法时抛出 ValueError。"""
    raw = url.strip()
    if not raw:
        raise ValueError("empty url")
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError(f"unsupported url scheme: {parts.scheme!r}")
    if not parts.hostname:
        raise ValueError(f"url has no host: {raw!r}")

    host = parts.hostname.lower()
    port = parts.port
    netloc = host
    if port and port not in (80, 443):
        netloc = f"{host}:{port}"
    if parts.username:
        userinfo = parts.username
        if parts.password:
            userinfo += f":{parts.password}"
        netloc = f"{userinfo}@{netloc}"

    path = parts.path or "/"
    # 折叠重复斜杠
    while "//" in path:
        path = path.replace("//", "/")
    if len(path) > 1:
        path = path.rstrip("/")

    query_pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _is_tracking_param(k)]
    query_pairs.sort()
    query = urlencode(query_pairs, doseq=True)

    return urlunsplit(("https", netloc, path, query, ""))


def url_hash(canonical_url: str) -> str:
    """一级去重键：sha256(canonical_url)，对应 raw_documents.url_hash。"""
    return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()


def content_hash(text: str) -> str:
    """二级去重键：规范化正文（空白折叠）的 sha256，对应 raw_documents.content_hash。"""
    normalized = " ".join(text.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
