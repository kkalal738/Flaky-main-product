"""Langfuse setup. Returns a LangChain callback handler when credentials are present;
otherwise returns None so the agent still runs locally without Langfuse."""
from __future__ import annotations

import logging
import os
from functools import lru_cache

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_langfuse_handler():
    """Return a singleton LangChain CallbackHandler, or None if not configured."""
    if not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"):
        logger.info("Langfuse not configured — skipping tracing")
        return None

    # langfuse v4+ moved the LangChain callback to langfuse.langchain and
    # reads credentials from env vars; v2/v3 took them as constructor kwargs.
    try:
        from langfuse.langchain import CallbackHandler  # v4+
        handler = CallbackHandler()
    except ImportError:
        from langfuse.callback import CallbackHandler  # v2/v3
        handler = CallbackHandler(
            public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
            secret_key=os.environ["LANGFUSE_SECRET_KEY"],
            host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        )
    logger.info("Langfuse handler initialised")
    return handler
