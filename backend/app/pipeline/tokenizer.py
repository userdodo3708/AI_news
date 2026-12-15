"""中文 + 英文关键词检索分词（Q3：应用层 jieba 分词写入 article_chunks.tsv）。"""

from __future__ import annotations

import logging
import re

_FALLBACK_RE = re.compile(r"[a-zA-Z0-9_]+|[一-鿿]")
_jieba_ready = False


def _jieba():
    global _jieba_ready
    import jieba

    if not _jieba_ready:
        jieba.setLogLevel(logging.WARNING)
        _jieba_ready = True
    return jieba


def tokenize_for_tsv(text: str) -> str:
    """返回以空格分隔的词序列，供 PostgreSQL `to_tsvector('simple', ...)` 使用。"""
    if not text:
        return ""
    try:
        tokens = [t.strip() for t in _jieba().cut_for_search(text) if t.strip()]
        if tokens:
            return " ".join(tokens)
    except Exception:  # noqa: BLE001  jieba 不可用时退化为按字/词切分
        pass
    return " ".join(_FALLBACK_RE.findall(text))
