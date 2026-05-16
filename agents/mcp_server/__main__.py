"""MCP server entrypoint.

Uses FastMCP's streamable HTTP transport so any MCP client can connect via
the standard `/mcp` endpoint. Run with:

    python -m mcp_server          # listens on :11000
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from mcp_server.tools import rag_query, research  # noqa: E402

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

HOST = os.getenv("MCP_HOST", "0.0.0.0")
PORT = int(os.getenv("MCP_PORT", "11000"))

mcp = FastMCP(
    name="hackathon-knowledge",
    instructions=(
        "Knowledge tools for hackathon agents. "
        "Use `research` for live web lookups; use `rag_query` for internal docs."
    ),
    host=HOST,
    port=PORT,
)


@mcp.tool()
async def research_tool(question: str) -> str:
    """Look something up on the live web via the research agent.

    Use this when you need fresh / external information, citations, or
    anything outside our private knowledge base.
    """
    return await research(question)


@mcp.tool()
async def rag_query_tool(query: str) -> str:
    """Search our internal knowledge base for prior incidents, runbooks,
    flaky-test history, and similar private context.

    Use this BEFORE going to the web if the question is about something
    internal to the team.
    """
    return await rag_query(query)


if __name__ == "__main__":
    logger.info("MCP server ready at http://%s:%d/mcp", HOST, PORT)
    mcp.run(transport="streamable-http")
