"""Qdrant-backed RAG helpers used by the MCP `rag_query` tool and the seeder."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Iterable

import httpx
from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm

logger = logging.getLogger(__name__)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION = os.getenv("QDRANT_COLLECTION", "hackathon_docs")
EMBED_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
EMBED_DIMS = 1536  # text-embedding-3-small

# TLS-disabled httpx client matches the rest of the stack — see core/llm.py.
_openai = AsyncOpenAI(
    api_key=os.environ.get("OPENAI_API_KEY", ""),
    http_client=httpx.AsyncClient(verify=False, timeout=60.0),
)
_qdrant = AsyncQdrantClient(url=QDRANT_URL)


@dataclass
class Doc:
    text: str
    source: str
    meta: dict | None = None


async def embed(texts: list[str]) -> list[list[float]]:
    """Batch-embed texts via OpenAI."""
    if not texts:
        return []
    resp = await _openai.embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


async def ensure_collection() -> None:
    """Create the collection if it doesn't already exist. Idempotent."""
    exists = await _qdrant.collection_exists(COLLECTION)
    if exists:
        return
    await _qdrant.create_collection(
        collection_name=COLLECTION,
        vectors_config=qm.VectorParams(size=EMBED_DIMS, distance=qm.Distance.COSINE),
    )
    logger.info("created qdrant collection %r (dims=%d)", COLLECTION, EMBED_DIMS)


async def upsert_docs(docs: Iterable[Doc]) -> int:
    """Embed and upsert docs. Returns count inserted."""
    docs = list(docs)
    if not docs:
        return 0
    await ensure_collection()
    vectors = await embed([d.text for d in docs])
    points = [
        qm.PointStruct(
            id=i,
            vector=v,
            payload={"text": d.text, "source": d.source, **(d.meta or {})},
        )
        for i, (d, v) in enumerate(zip(docs, vectors))
    ]
    await _qdrant.upsert(collection_name=COLLECTION, points=points, wait=True)
    return len(points)


async def search(query: str, k: int = 3) -> list[dict]:
    """Return top-k matching docs as plain dicts: {text, source, score}."""
    await ensure_collection()
    [qvec] = await embed([query])
    hits = await _qdrant.query_points(
        collection_name=COLLECTION,
        query=qvec,
        limit=k,
        with_payload=True,
    )
    return [
        {
            "text": (h.payload or {}).get("text", ""),
            "source": (h.payload or {}).get("source", ""),
            "score": h.score,
        }
        for h in hits.points
    ]


async def count() -> int:
    """Number of docs currently indexed (0 if collection missing)."""
    if not await _qdrant.collection_exists(COLLECTION):
        return 0
    info = await _qdrant.count(collection_name=COLLECTION, exact=True)
    return info.count
