"""Offline deterministic embedding boundary."""

from __future__ import annotations

import hashlib
import math
import struct
from collections.abc import Sequence

EMBEDDING_MODEL = "hash64-v1"
EMBEDDING_DIMENSIONS = 64


def _bucket(token: str) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % EMBEDDING_DIMENSIONS, 1.0 if value & 1 else -1.0


def hash_embedding(text: str) -> tuple[float, ...]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for token in text.lower().split():
        index, sign = _bucket(token)
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return tuple(vector)
    return tuple(value / norm for value in vector)


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=False))


def pack_vector(vector: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


def unpack_vector(payload: bytes) -> tuple[float, ...]:
    count = len(payload) // 4
    return struct.unpack(f"<{count}f", payload[: count * 4])
