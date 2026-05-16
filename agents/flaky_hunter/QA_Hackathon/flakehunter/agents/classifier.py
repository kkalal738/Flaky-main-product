"""Classifier Agent — LLM classifies each failure as flaky / real_regression / env_issue."""
import json
import logging
from rich.console import Console
from openai import OpenAI
from flakehunter.state import FlakeHunterState
from flakehunter.config import (
    OPENAI_API_KEY, OPENAI_MODEL,
    CLASSIFICATION_CONFIDENCE_THRESHOLD, FLAKE_SCORE_HEURISTIC_THRESHOLD,
)

logger = logging.getLogger(__name__)
console = Console()

SYSTEM_PROMPT = (
    "You are a QA expert classifying CI test failures. "
    "You always respond with a single-line JSON object and no other text."
)

CLASSIFICATION_PROMPT = """Classify the following CI test failure.

Given a failing test, classify it as exactly one of:
- "flaky"          → intermittent failure not caused by a code defect (race condition, randomness, network, timing)
- "real_regression"→ a real bug introduced by recent code (deterministic failure, clear assertion mismatch, code-logic error)
- "env_issue"      → environment/configuration problem (missing file, wrong env var, infrastructure)

Evidence:
- Test name: {name}
- Error type: {error_type}
- Error message: {error_message}
- Stack trace (truncated):
{stack_trace}

- Pass rate over last {history_len} runs: {flake_score:.0%}
- Run history (T=pass, F=fail): {run_history_str}

- Last commit touching the test file:
  - Author: {author} <{author_email}>
  - SHA: {sha}
  - Message: {commit_message}
  - Date: {date}

Respond ONLY with a JSON object on a single line, no prose, no markdown fences:
{{"classification":"flaky|real_regression|env_issue","confidence":0.0-1.0,"reasoning":"one short sentence"}}
"""


def classifier_node(state: FlakeHunterState) -> FlakeHunterState:
    console.rule("[bold cyan]🤖 Classifier Agent (OpenAI)[/bold cyan]")
    failures = state.get("failures", [])
    if not failures:
        return state

    if not OPENAI_API_KEY:
        console.print("[yellow]⚠ OPENAI_API_KEY unset — using heuristic fallback for all[/yellow]")
        for f in failures:
            _apply_heuristic(f)
            state.setdefault("used_fallbacks", []).append(f"classifier:no_api_key:{f['name']}")
        state["failures"] = failures
        return state

    client = OpenAI(api_key=OPENAI_API_KEY)

    for f in failures:
        prompt = CLASSIFICATION_PROMPT.format(
            name=f.get("name", ""),
            error_type=f.get("error_type", ""),
            error_message=f.get("error_message", ""),
            stack_trace=(f.get("stack_trace", "") or "")[:1500],
            history_len=len(f.get("run_history", []) or []),
            flake_score=f.get("flake_score", 0.0) or 0.0,
            run_history_str="".join("T" if r else "F" for r in (f.get("run_history") or [])),
            author=f.get("suspect_commit_author", "unknown"),
            author_email=f.get("suspect_commit_author_email", ""),
            sha=f.get("suspect_commit_sha", ""),
            commit_message=f.get("suspect_commit_message", ""),
            date=f.get("suspect_commit_date", ""),
        )

        try:
            resp = client.chat.completions.create(
                model=OPENAI_MODEL,
                max_tokens=256,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            )
            text = (resp.choices[0].message.content or "").strip()
            data = _extract_json(text)
            f["classification"] = data["classification"]
            f["classification_confidence"] = float(data.get("confidence", 0.0))
            f["classification_reasoning"] = data.get("reasoning", "")
            f["classification_source"] = f"openai:{OPENAI_MODEL}"

            if f["classification_confidence"] < CLASSIFICATION_CONFIDENCE_THRESHOLD:
                console.print(
                    f"[yellow]⚠ Low confidence ({f['classification_confidence']:.2f}) "
                    f"— applying heuristic for {f['name']}[/yellow]"
                )
                state.setdefault("used_fallbacks", []).append(f"classifier:low_confidence:{f['name']}")
                _apply_heuristic(f)
        except Exception as e:
            logger.warning(f"LLM classification failed: {e}")
            state.setdefault("used_fallbacks", []).append(f"classifier:exception:{f['name']}")
            _apply_heuristic(f)

        color = {
            "flaky": "yellow",
            "real_regression": "red",
            "env_issue": "magenta",
        }.get(f.get("classification", ""), "white")
        console.print(
            f"   [yellow]•[/yellow] {f['name']:50s} → "
            f"[bold {color}]{f.get('classification', '?')}[/bold {color}] "
            f"(conf={f.get('classification_confidence', 0):.2f}, src={f.get('classification_source')})"
        )
        console.print(f"     [dim]reason: {f.get('classification_reasoning', '')}[/dim]")

    state["failures"] = failures
    return state


def _apply_heuristic(f):
    """Fallback rule: flake_score > 0.3 = flaky; FileNotFoundError-like = env_issue; else real_regression."""
    err_type = (f.get("error_type") or "").lower()
    err_msg = (f.get("error_message") or "").lower()
    stack = (f.get("stack_trace") or "").lower()
    flake_score = f.get("flake_score") or 0.0

    if any(k in err_type for k in ["filenotfound", "oserror"]) or "no such file" in stack:
        cls = "env_issue"
    elif 0.05 < flake_score < 0.95:
        cls = "flaky"
    else:
        cls = "real_regression"

    f["classification"] = cls
    f["classification_confidence"] = 0.5
    f["classification_reasoning"] = "Heuristic fallback (no/low-confidence LLM response)"
    f["classification_source"] = "heuristic-fallback"


def _extract_json(text: str) -> dict:
    """Pull JSON object out of the model response."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON object found in: {text}")
    return json.loads(text[start:end + 1])
