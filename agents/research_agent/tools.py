"""Live external tools: DuckDuckGo search + URL fetch. No mocks."""
from __future__ import annotations

import httpx
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
from langchain_core.tools import tool


@tool
def web_search(query: str, max_results: int = 5) -> str:
    """Search the web via DuckDuckGo and return titles + URLs + snippets."""
    with DDGS() as ddgs:
        hits = list(ddgs.text(query, max_results=max_results))
    if not hits:
        return "No results."
    return "\n\n".join(
        f"{i+1}. {h.get('title','')}\n   {h.get('href','')}\n   {h.get('body','')}"
        for i, h in enumerate(hits)
    )


@tool
def fetch_url(url: str) -> str:
    """Fetch a URL and return readable text (first ~4000 chars)."""
    try:
        # verify=False matches the LLM client's stance; see core/llm.py.
        with httpx.Client(timeout=15.0, follow_redirects=True, verify=False) as client:
            r = client.get(url, headers={"User-Agent": "hackathon-agent/0.1"})
            r.raise_for_status()
    except httpx.HTTPError as e:
        return f"HTTP error fetching {url}: {e}"

    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ").split())
    return text[:4000]
