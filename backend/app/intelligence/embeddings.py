"""Configurable embedding provider (none | local_hash | openai_compat) and stdlib cosine sim."""

import hashlib
import math
import re
from collections.abc import Sequence

import httpx

from app.core.config import Settings

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _local_hash_embed(text: str, dim: int) -> list[float]:
    """Deterministic unit-normalized feature-hashing vector (zero external calls / deps)."""
    if dim <= 0:
        return []
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall(text.lower())
    features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


async def embed_texts(texts: Sequence[str], settings: Settings) -> list[list[float]]:
    if not texts or settings.embedding_provider == "none":
        return []
    if settings.embedding_provider == "local_hash":
        return [_local_hash_embed(t, settings.embedding_dim) for t in texts]

    # openai_compat via already-installed httpx — never silently fall back to hash vectors.
    if not settings.embedding_api_key:
        raise ValueError(
            "EMBEDDING_API_KEY is required when EMBEDDING_PROVIDER=openai_compat "
            "(use EMBEDDING_PROVIDER=local_hash for offline deterministic vectors)"
        )
    url = f"{settings.embedding_base_url.rstrip('/')}/embeddings"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {settings.embedding_api_key}"},
            json={
                "model": settings.embedding_model,
                "input": list(texts),
                "dimensions": settings.embedding_dim,
            },
        )
        resp.raise_for_status()
        data = sorted(resp.json()["data"], key=lambda item: item["index"])
        return [[float(x) for x in item["embedding"]] for item in data]
