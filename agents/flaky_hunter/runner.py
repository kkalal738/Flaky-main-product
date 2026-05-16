"""Bridge from our LangGraph agent to the bundled FlakeHunter pipeline.

FlakeHunter lives at ./QA_Hackathon/flakehunter as a self-contained package.
We add its parent dir to sys.path lazily so the rest of our codebase isn't
affected, then invoke its compiled graph.

Two modes:
    local  — analyze the bundled sample_project (default fallback)
    github — analyze a real GitHub Actions run when a URL is in the prompt
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Path to the bundled FlakeHunter checkout.
_QA_HACKATHON = Path(__file__).resolve().parent / "QA_Hackathon"

# Regex for GitHub Actions run URLs (the format FlakeHunter expects).
_GH_RUN_URL_RE = re.compile(
    r"https?://github\.com/[\w.-]+/[\w.-]+/actions/runs/\d+",
    re.IGNORECASE,
)


def _ensure_on_path() -> None:
    p = str(_QA_HACKATHON)
    if p not in sys.path:
        sys.path.insert(0, p)
    # Also load QA_Hackathon/.env so FlakeHunter picks up GITHUB_TOKEN, Jira
    # creds, etc. — they live alongside the bundled code, not in our main .env.
    try:
        from dotenv import load_dotenv  # noqa: PLC0415

        load_dotenv(_QA_HACKATHON / ".env", override=False)
    except Exception:
        pass


def extract_github_run_url(text: str) -> Optional[str]:
    """Return the first GitHub Actions run URL in the text, or None."""
    m = _GH_RUN_URL_RE.search(text or "")
    return m.group(0) if m else None


def _generate_junit_xml(sample_project: Path) -> Path:
    junit_xml = sample_project / "results.xml"
    try:
        subprocess.run(
            [sys.executable, "-m", "pytest", "--junitxml", str(junit_xml),
             "-q", "--no-header"],
            cwd=sample_project,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        logger.warning("pytest run for FlakeHunter timed out")
    if not junit_xml.exists():
        raise RuntimeError(f"pytest didn't produce {junit_xml}")
    return junit_xml


def _format_summary(final_state: dict) -> str:
    failures = final_state.get("failures") or []
    summary = final_state.get("summary") or {}
    mode = final_state.get("mode", "local")
    run_url = final_state.get("github_run_url")
    pr = final_state.get("pr_number")

    if not failures:
        return f"FlakeHunter ({mode}) ran but found no failing tests."

    lines = ["**FlakeHunter results**", f"- Mode: **{mode}**"]
    if run_url:
        lines.append(f"- Run URL: {run_url}")
    if pr:
        lines.append(f"- Linked PR: #{pr}")
    lines.append(f"- Failing tests analyzed: **{len(failures)}**")
    if summary:
        bits = ", ".join(f"{k}: {v}" for k, v in summary.items())
        lines.append(f"- Classification: {bits}")

    lines.append("\n**Per-test breakdown:**")
    for f in failures[:6]:
        name = f.get("name") or "?"
        cls = f.get("classification") or "?"
        conf = f.get("classification_confidence")
        score = f.get("flake_score")
        reason = (f.get("classification_reasoning") or "").strip().replace("\n", " ")
        bits = [f"`{name}`", f"→ **{cls}**"]
        if conf is not None:
            bits.append(f"(conf {conf:.2f})")
        if score is not None:
            bits.append(f"(flake-score {score:.2f})")
        line = " ".join(bits)
        if reason:
            line += f"\n    {reason[:200]}"
        action = f.get("action_taken")
        if action:
            artifact = f.get("action_artifact") or ""
            line += f"\n    → action: {action} {artifact}".rstrip()
        lines.append(f"- {line}")
    if len(failures) > 6:
        lines.append(f"- … and {len(failures) - 6} more")

    fallbacks = final_state.get("used_fallbacks") or []
    if fallbacks:
        lines.append(f"\n_Fallbacks used: {', '.join(fallbacks)}_")

    return "\n".join(lines)


# ── local mode ─────────────────────────────────────────────────────

def _run_local_sync() -> dict:
    from flakehunter.config import SAMPLE_PROJECT_PATH  # noqa: PLC0415
    from flakehunter.orchestrator import build_graph  # noqa: PLC0415

    if not SAMPLE_PROJECT_PATH.exists():
        raise RuntimeError(f"FlakeHunter sample project missing at {SAMPLE_PROJECT_PATH}")

    junit_xml = _generate_junit_xml(SAMPLE_PROJECT_PATH)
    graph = build_graph()
    initial_state: dict = {
        "mode": "local",
        "sample_project_path": str(SAMPLE_PROJECT_PATH),
        "junit_xml_path": str(junit_xml),
        "failures": [],
        "current_index": 0,
        "errors": [],
        "used_fallbacks": [],
    }
    return graph.invoke(initial_state)


# ── github mode ────────────────────────────────────────────────────

def _run_github_sync(run_url: str) -> dict:
    """Fetch the run's artifact + linked PR, then invoke FlakeHunter."""
    from flakehunter.config import GITHUB_ENABLED  # noqa: PLC0415
    from flakehunter.orchestrator import build_graph  # noqa: PLC0415
    from flakehunter.tools.github_client import GitHubClient  # noqa: PLC0415

    if not GITHUB_ENABLED:
        raise RuntimeError(
            "GITHUB_TOKEN not set — cannot analyze a real run. "
            "Add it to QA_Hackathon/.env."
        )

    owner, repo, run_id = GitHubClient.parse_run_url(run_url)
    gh = GitHubClient()

    artifact_bytes = gh.download_artifact(owner, repo, run_id, "test")
    if not artifact_bytes:
        raise RuntimeError(
            "Could not find a JUnit XML artifact on that run. "
            "The workflow must upload one named like 'test-results'."
        )

    tmpdir = Path(tempfile.mkdtemp(prefix="flakehunter_"))
    zip_path = tmpdir / "artifact.zip"
    zip_path.write_bytes(artifact_bytes)
    shutil.unpack_archive(str(zip_path), str(tmpdir))
    xml_candidates = list(tmpdir.rglob("*.xml"))
    if not xml_candidates:
        raise RuntimeError("Artifact downloaded but no XML inside")
    junit_xml = xml_candidates[0]
    pr_number = gh.get_pr_for_run(owner, repo, run_id)

    graph = build_graph()
    initial_state: dict = {
        "mode": "github",
        "github_run_url": run_url,
        "repo_owner": owner,
        "repo_name": repo,
        "run_id": run_id,
        "pr_number": pr_number,
        "junit_xml_path": str(junit_xml),
        "failures": [],
        "current_index": 0,
        "errors": [],
        "used_fallbacks": [],
    }
    return graph.invoke(initial_state)


# ── public entrypoint ──────────────────────────────────────────────

async def run_flake_analysis(question: str = "") -> str:
    """Run FlakeHunter. Picks github mode if the prompt contains a run URL,
    otherwise local mode on the bundled sample_project."""
    _ensure_on_path()
    run_url = extract_github_run_url(question)

    def _sync() -> str:
        try:
            if run_url:
                logger.info("FlakeHunter github mode → %s", run_url)
                final_state = _run_github_sync(run_url)
            else:
                logger.info("FlakeHunter local mode (no run URL in prompt)")
                final_state = _run_local_sync()
        except Exception as e:
            logger.exception("FlakeHunter failed")
            return f"FlakeHunter failed: {type(e).__name__}: {e}"

        try:
            (_QA_HACKATHON / ".flakehunter_cache" / "last_run.json").write_text(
                json.dumps(final_state, default=str, indent=2)
            )
        except Exception:
            pass
        return _format_summary(final_state)

    return await asyncio.to_thread(_sync)
