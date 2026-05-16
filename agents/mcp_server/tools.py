"""MCP tool implementations.

`research(question)` calls the research_agent over A2A (real external work).
`rag_query(query)` is a stub for now — swap in a real vector store later.
"""
from __future__ import annotations

import logging
import os
import uuid

import httpx

logger = logging.getLogger(__name__)

RESEARCH_AGENT_URL = os.getenv("RESEARCH_AGENT_URL", "http://localhost:10010/")


async def research(question: str) -> str:
    """Ask the research agent to answer a question using the live web.

    Calls the research_agent over A2A. Returns the agent's final answer text.
    """
    msg_id = str(uuid.uuid4())
    payload = {
        "jsonrpc": "2.0",
        "id": msg_id,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [{"kind": "text", "text": question}],
                "messageId": msg_id,
            }
        },
    }
    # verify=False matches the rest of the stack (see core/llm.py rationale).
    async with httpx.AsyncClient(timeout=90.0, verify=False) as client:
        r = await client.post(RESEARCH_AGENT_URL, json=payload)
        r.raise_for_status()
        data = r.json()

    if "error" in data:
        return f"research agent error: {data['error'].get('message','unknown')}"

    artifacts = (data.get("result") or {}).get("artifacts") or []
    for a in artifacts:
        for p in a.get("parts", []):
            text = p.get("text") or ""
            if text:
                return text
    return "research agent returned no text"


async def rag_query(query: str) -> str:
    """Query the internal RAG index (Qdrant + OpenAI embeddings)."""
    from . import rag

    n = await rag.count()
    if n == 0:
        return (
            "RAG index is empty. Seed it first with: "
            "`python -m mcp_server.seed`"
        )

    hits = await rag.search(query, k=3)
    if not hits:
        return f"No relevant documents found for: {query!r}"

    lines = [f"Top {len(hits)} matches from internal docs (index size: {n}):\n"]
    for i, h in enumerate(hits, 1):
        lines.append(
            f"[{i}] (score={h['score']:.3f}, source={h['source']})\n{h['text']}\n"
        )
    return "\n".join(lines)
