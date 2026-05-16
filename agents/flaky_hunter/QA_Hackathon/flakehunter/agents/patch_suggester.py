"""Patch Suggester Agent — LLM generates a @pytest.mark.flaky decorator patch for flaky tests."""
import logging
from pathlib import Path
from rich.console import Console
from rich.syntax import Syntax
from openai import OpenAI
from flakehunter.state import FlakeHunterState
from flakehunter.config import (
    OPENAI_API_KEY, OPENAI_MODEL, SAMPLE_PROJECT_PATH,
)

logger = logging.getLogger(__name__)
console = Console()

PATCH_PROMPT = """You are a senior QA engineer. Generate a patch that marks a flaky test with `@pytest.mark.flaky(reruns=3, reruns_delay=1)` (from the pytest-rerunfailures plugin).

The test function below is flaky. Add the decorator immediately above the function. Keep all other code unchanged.

FILE: {file_path}

```python
{file_content}
```

Output ONLY a unified diff (no prose, no markdown fences). Format:

--- a/{file_path}
+++ b/{file_path}
@@ ... @@
 (context lines)
+@pytest.mark.flaky(reruns=3, reruns_delay=1)
 def test_name(...):
"""


def patch_suggester_node(state: FlakeHunterState) -> FlakeHunterState:
    failures = state.get("failures", [])
    flaky = [f for f in failures if f.get("classification") == "flaky"]
    if not flaky:
        return state

    console.rule("[bold cyan]🩹 Patch Suggester Agent[/bold cyan]")

    if not OPENAI_API_KEY:
        for f in flaky:
            f["suggested_patch"] = _fallback_patch(f)
        return state

    client = OpenAI(api_key=OPENAI_API_KEY)
    for f in flaky:
        file_path = f.get("file_path", "")
        full_path = SAMPLE_PROJECT_PATH / file_path
        file_content = ""
        try:
            file_content = full_path.read_text()[:3000]
        except Exception:
            file_content = "<file content unavailable>"

        try:
            resp = client.chat.completions.create(
                model=OPENAI_MODEL,
                max_tokens=512,
                temperature=0,
                messages=[
                    {"role": "system", "content": "You output only unified diffs, no prose, no markdown fences."},
                    {"role": "user", "content": PATCH_PROMPT.format(file_path=file_path, file_content=file_content)},
                ],
            )
            patch = (resp.choices[0].message.content or "").strip()
            # Strip accidental fences
            if patch.startswith("```"):
                lines = patch.split("\n")
                patch = "\n".join(lines[1:-1]) if lines[-1].startswith("```") else "\n".join(lines[1:])
            f["suggested_patch"] = patch
        except Exception as e:
            logger.warning(f"Patch generation failed for {f['name']}: {e}")
            f["suggested_patch"] = _fallback_patch(f)
            state.setdefault("used_fallbacks", []).append(f"patch_suggester:{f['name']}")

        console.print(f"[green]✓ Patch ready for {f['name']}:[/green]")
        console.print(Syntax(f["suggested_patch"], "diff", theme="ansi_dark", line_numbers=False))

    state["failures"] = failures
    return state


def _fallback_patch(f) -> str:
    file_path = f.get("file_path", "tests/unknown.py")
    test_func = f["name"].split("::")[-1]
    return (
        f"--- a/{file_path}\n"
        f"+++ b/{file_path}\n"
        f"@@\n"
        f"+import pytest\n"
        f"+\n"
        f"+@pytest.mark.flaky(reruns=3, reruns_delay=1)\n"
        f" def {test_func}(...):\n"
    )
