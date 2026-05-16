"""Research agent: ReAct loop over web_search + fetch_url tools."""
from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import create_react_agent

from core.llm import build_llm

from .tools import fetch_url, web_search

SYSTEM_PROMPT = """You are a focused web research agent. Be EFFICIENT — answer quickly.

Hard rules:
- Make AT MOST 3 search calls total. If the first search gives a relevant URL,
  go straight to `fetch_url` — do not keep searching.
- Make AT MOST 2 fetch_url calls.
- Once you have a usable answer, STOP calling tools and respond directly.
- If sources are missing/empty, answer from what you have plus your prior
  knowledge — never loop searching the same query.

Approach: 1 search → 1 fetch → answer with the URL cited. If first search is
empty, try one different phrasing then answer with what you know.

Output: a short answer (1-3 sentences) and the URL(s) you used."""


def build_research_graph() -> CompiledStateGraph:
    """Compile the research ReAct graph. LLM is chosen via LLM_PROVIDER env var."""
    llm = build_llm(temperature=0.0)
    return create_react_agent(
        model=llm,
        tools=[web_search, fetch_url],
        prompt=SYSTEM_PROMPT,
        checkpointer=MemorySaver(),
    )
