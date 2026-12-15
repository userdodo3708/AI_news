"""文章分块（article_chunks）：按字符数滑动窗口，优先在句末/换行处切分，相邻块保留 overlap。"""

from __future__ import annotations

import re

_WS_RE = re.compile(r"[ \t]+")
_SENTENCE_ENDINGS = ("。", "！", "？", ". ", "! ", "? ", "\n")


def _normalize(text: str) -> str:
    lines = [_WS_RE.sub(" ", line).strip() for line in (text or "").splitlines()]
    return "\n".join(line for line in lines if line)


def chunk_text(text: str, *, size: int = 800, overlap: int = 100) -> list[str]:
    text = _normalize(text)
    if not text:
        return []
    size = max(50, int(size))
    overlap = max(0, min(int(overlap), size // 2))
    if len(text) <= size:
        return [text]

    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(length, start + size)
        if end < length:
            window = text[start:end]
            cut = -1
            for marker in _SENTENCE_ENDINGS:
                pos = window.rfind(marker)
                if pos != -1:
                    cut = max(cut, pos + len(marker))
            if cut >= int(size * 0.55):  # 只在窗口后 45% 范围内取句末，避免块过小
                end = start + cut
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break
        start = max(start + 1, end - overlap)
    return chunks
