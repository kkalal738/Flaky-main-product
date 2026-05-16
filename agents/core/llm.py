"""Provider-agnostic LLM factory. Swap providers via env var, no code changes.

NOTE: TLS verification is DISABLED for the OpenAI client (user request) so
the agent works on machines without a system CA bundle (e.g. Homebrew Python
on macOS that can't find certs). This is INSECURE on untrusted networks
(hackathon wifi, public hotspots) because an attacker can MITM the connection
and steal your OPENAI_API_KEY. Re-enable verification by removing the
http_*_client kwargs below before shipping anywhere serious.
"""
from __future__ import annotations

import os
import warnings

import httpx
import urllib3
from langchain_core.language_models.chat_models import BaseChatModel

# Suppress the noisy "InsecureRequestWarning" since we know we disabled it.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings("ignore", message="Unverified HTTPS request")


def _insecure_clients() -> dict:
    """httpx clients with TLS verification disabled — passed to ChatOpenAI."""
    return {
        "http_client": httpx.Client(verify=False, timeout=60.0),
        "http_async_client": httpx.AsyncClient(verify=False, timeout=60.0),
    }


def build_llm(temperature: float = 0.0) -> BaseChatModel:
    """Return a ChatModel based on LLM_PROVIDER env var.

    Supported: "openai" (default) | "gemini"
    """
    provider = os.getenv("LLM_PROVIDER", "openai").lower()

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            temperature=temperature,
            api_key=os.environ["OPENAI_API_KEY"],
            **_insecure_clients(),
        )

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
            temperature=temperature,
            api_key=os.environ["GOOGLE_API_KEY"],
        )

    raise ValueError(f"Unknown LLM_PROVIDER={provider!r}. Use 'openai' or 'gemini'.")
