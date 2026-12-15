"""SimHash 近重复检测（去重 L3，64 位）。

- 特征：小写英文/数字词 + 单个汉字（对中文按字切分，避免依赖分词器）
- 哈希：blake2b(8 字节) 保证跨进程稳定（不使用 Python 内置 hash）
- 海明距离阈值默认 ≤ 3（见 settings.simhash_max_distance）
"""

from __future__ import annotations

import hashlib
import re

TOKEN_RE = re.compile(r"[a-z0-9]+|[一-鿿]")
MASK64 = (1 << 64) - 1
SIGN64 = 1 << 63


def _token_hash(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")


def simhash64(text: str) -> int:
    """返回无符号 64 位 SimHash；空文本返回 0。"""
    tokens = TOKEN_RE.findall((text or "").lower())
    if not tokens:
        return 0
    vector = [0] * 64
    for token in tokens:
        h = _token_hash(token)
        for bit in range(64):
            vector[bit] += 1 if (h >> bit) & 1 else -1
    result = 0
    for bit in range(64):
        if vector[bit] > 0:
            result |= 1 << bit
    return result


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def to_signed_64(value: int) -> int:
    """无符号 64 位 → PostgreSQL bigint（有符号）存储值。"""
    value &= MASK64
    return value - (1 << 64) if value >= SIGN64 else value


def from_signed_64(value: int) -> int:
    """PostgreSQL bigint → 无符号 64 位。"""
    return value & MASK64
