"""FlakyHunter LangGraph flow.

    START → router → tool → flaky_hunter → respond → END

- router         : LLM classifies intent (research | rag)
- tool           : create_react_agent with the chosen MCP tool, executes the lookup
- flaky_hunter   : placeholder (real flaky-test analysis goes here later)
- respond        : LLM synthesizes the final answer for the user

Kept simple on purpose — the user explicitly said "for now".
"""
from __future__ import annotations

import logging
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import create_react_agent

from core.llm import build_llm

from .mcp_client import get_mcp_tools
from .runner import run_flake_analysis

logger = logging.getLogger(__name__)

Intent = Literal[
    "research",
    "rag",
    "both",            # rag + research
    "analyze",
    "analyze+rag",     # FlakeHunter + cross-reference internal RAG
    "analyze+research",  # FlakeHunter + cross-reference live web
    "analyze+both",    # FlakeHunter + both knowledge sources
]


def _wants_analyze(intent: Intent | None) -> bool:
    return bool(intent) and "analyze" in intent  # type: ignore[operator]


def _wants_rag(intent: Intent | None) -> bool:
    return intent in ("rag", "both", "analyze+rag", "analyze+both")


def _wants_research(intent: Intent | None) -> bool:
    return intent in ("research", "both", "analyze+research", "analyze+both")


class HunterState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    intent: Intent | None
    tool_output: str | None
    hunter_output: str | None
    final_answer: str | None


ROUTER_SYSTEM = """You are a router for the FlakyHunter agent.

Classify the user's question into exactly ONE of:
  - "research"          : pure external lookup (latest release, public docs, news)
  - "rag"               : pure internal lookup (our runbooks, prior incidents, our codebase)
  - "both"              : needs internal context AND external info to answer well
                          (e.g. "compare our runbook with the latest framework changelog")
  - "analyze"           : run flaky-test analysis on the project (e.g. "analyze the run",
                          "classify the failures", "scan for flakes")
  - "analyze+rag"       : run analysis AND cross-reference with our internal runbooks/RAG
                          (e.g. "analyze and compare with what our runbooks say",
                                "find flaky tests and pull in our past incident notes")
  - "analyze+research"  : run analysis AND look up external fixes/best-practices
                          (e.g. "analyze this run and find the latest fix in Playwright")
  - "analyze+both"      : run analysis AND pull both internal and external context

Reply with EXACTLY one of those labels (no quotes). Nothing else."""


RESPOND_SYSTEM = """You are FlakyHunter, a helpful assistant for QA engineers.

You have been given:
  - The user's question
  - Optional tool output (web research or internal RAG)
  - Optional FlakyHunter analysis report (when the user asked to analyze tests)

Write a concise, direct final answer for the user.

Important rules:
- If a FlakyHunter analysis report is present, preserve its structure
  (the per-test breakdown with classifications) verbatim. Do not rewrite it.
- If BOTH analysis report AND tool output are present, the user asked you
  to cross-reference. After the verbatim analysis section, add a
  **"Cross-references"** section that ties each classified failure to the
  matching runbook entry / external doc from the tool output. Cite sources.
  Keep it tight — one bullet per failure where a reference applies.
- If only tool output is present, cite URLs when given.
- If everything is empty, say so honestly."""


def _pick_tool(tools: list[BaseTool], intent: Intent) -> BaseTool | None:
    needle = "research" if intent == "research" else "rag"
    for t in tools:
        if needle in t.name:
            return t
    return None


def _last_user_text(messages: list[BaseMessage]) -> str:
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            return m.content if isinstance(m.content, str) else str(m.content)
    return ""


def build_hunter_graph_factory():
    """Returns an async function that compiles the graph on first call.

    We need async init because MCP tools load over network. The compiled graph
    is cached after first build.
    """
    llm = build_llm(temperature=0.0)
    compiled: dict = {}

    async def get_graph() -> CompiledStateGraph:
        if "graph" in compiled:
            return compiled["graph"]

        tools = list(await get_mcp_tools())

        # Single react agent with BOTH MCP tools; node 2 hints it which to use.
        react = create_react_agent(model=llm, tools=tools)

        async def router_node(state: HunterState) -> HunterState:
            question = _last_user_text(state["messages"])
            resp = await llm.ainvoke(
                [SystemMessage(content=ROUTER_SYSTEM), HumanMessage(content=question)]
            )
            choice = (resp.content if isinstance(resp.content, str) else str(resp.content)).strip().lower()
            # Parse — match the longest label first to disambiguate compounds.
            # The LLM is asked to reply with one of the labels verbatim, but we
            # also accept variants like "analyze and rag".
            for label in (
                "analyze+both",
                "analyze+rag",
                "analyze+research",
                "analyze",
                "both",
                "research",
                "rag",
            ):
                if label in choice:
                    intent: Intent = label  # type: ignore[assignment]
                    break
            else:
                # Last-resort heuristic from raw keywords.
                wants_an = "analyze" in choice or "flake" in choice
                wants_rg = "rag" in choice or "internal" in choice or "runbook" in choice
                wants_rs = "research" in choice or "web" in choice or "latest" in choice
                if wants_an and wants_rg and wants_rs:
                    intent = "analyze+both"
                elif wants_an and wants_rg:
                    intent = "analyze+rag"
                elif wants_an and wants_rs:
                    intent = "analyze+research"
                elif wants_an:
                    intent = "analyze"
                elif wants_rg and wants_rs:
                    intent = "both"
                elif wants_rs:
                    intent = "research"
                else:
                    intent = "rag"
            logger.info("router → %s", intent)
            return {"intent": intent}

        async def tool_node(state: HunterState) -> HunterState:
            question = _last_user_text(state["messages"])
            intent = state.get("intent") or "research"

            use_rag = _wants_rag(intent)
            use_research = _wants_research(intent)

            # Pure 'analyze' (no rag/research): skip MCP tools entirely.
            if not use_rag and not use_research:
                return {"tool_output": None}

            wanted: list[str] = []
            if use_rag:
                t = _pick_tool(tools, "rag")
                if t:
                    wanted.append(t.name)
            if use_research:
                t = _pick_tool(tools, "research")
                if t:
                    wanted.append(t.name)

            if len(wanted) == 2:
                tool_hint = (
                    f"Call BOTH of these tools ONCE each (one focused query per tool): "
                    f"{wanted}. Then stop. Do not call the same tool twice."
                )
            elif len(wanted) == 1:
                tool_hint = (
                    f"Call the '{wanted[0]}' tool ONCE with a focused query, then stop."
                )
            else:
                tool_hint = "Pick the best tool and answer."

            # When we're ALSO going to run FlakeHunter, frame the query so the
            # tool output is gathering context for the analysis, not answering
            # the user directly.
            if _wants_analyze(intent):
                tool_hint += (
                    " The user also asked us to run FlakeHunter analysis next, "
                    "so your tool query should pull background context "
                    "(runbooks / past incidents / known fixes) for the failures, "
                    "not try to answer the user directly."
                )

            prompt = f"{tool_hint}\n\nUser question: {question}"
            result = await react.ainvoke({"messages": [HumanMessage(content=prompt)]})
            output = ""
            for m in reversed(result.get("messages", [])):
                if isinstance(m, AIMessage) and isinstance(m.content, str) and m.content.strip():
                    output = m.content
                    break
            return {"tool_output": output}

        async def flaky_hunter_node(state: HunterState) -> HunterState:
            """Run the bundled FlakeHunter pipeline when the router asked for it.

            For other intents this node is a no-op pass-through so research/rag
            queries stay snappy.
            """
            if not _wants_analyze(state.get("intent")):
                return {"hunter_output": None}

            question = _last_user_text(state["messages"])
            logger.info("flaky_hunter_node → running FlakeHunter (question carries URL?: %s)",
                        bool(question and "github.com" in question and "/actions/runs/" in question))
            try:
                report = await run_flake_analysis(question)
            except Exception as e:
                logger.exception("FlakeHunter run failed")
                report = f"FlakeHunter run failed: {type(e).__name__}: {e}"
            return {"hunter_output": report}

        async def respond_node(state: HunterState) -> HunterState:
            question = _last_user_text(state["messages"])
            context = (
                f"User question:\n{question}\n\n"
                f"Tool output ({state.get('intent')}):\n{state.get('tool_output') or '(empty)'}\n\n"
                f"FlakyHunter note:\n{state.get('hunter_output') or '(none)'}"
            )
            resp = await llm.ainvoke(
                [SystemMessage(content=RESPOND_SYSTEM), HumanMessage(content=context)]
            )
            text = resp.content if isinstance(resp.content, str) else str(resp.content)
            return {
                "final_answer": text,
                "messages": [AIMessage(content=text)],
            }

        graph = StateGraph(HunterState)
        graph.add_node("router", router_node)
        graph.add_node("tool", tool_node)
        graph.add_node("flaky_hunter", flaky_hunter_node)
        graph.add_node("respond", respond_node)

        graph.add_edge(START, "router")
        graph.add_edge("router", "tool")
        graph.add_edge("tool", "flaky_hunter")
        graph.add_edge("flaky_hunter", "respond")
        graph.add_edge("respond", END)

        compiled["graph"] = graph.compile()
        return compiled["graph"]

    return get_graph
