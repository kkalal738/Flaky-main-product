"""Flake Scorer Agent — computes flake score from run history.

- `--local` mode: runs pytest N times locally to build authentic history.
- `--github` mode: queries GitHub Actions workflow runs for past results.
"""
import json
import logging
import subprocess
import sys
from pathlib import Path
from rich.console import Console
from flakehunter.state import FlakeHunterState, TestFailure
from flakehunter.config import (
    SAMPLE_PROJECT_PATH, CACHE_DIR, FLAKE_HISTORY_RUNS, GITHUB_ENABLED,
)
from flakehunter.tools.junit_parser import parse_junit_xml

logger = logging.getLogger(__name__)
console = Console()


def flake_scorer_node(state: FlakeHunterState) -> FlakeHunterState:
    console.rule("[bold cyan]📊 Flake Scorer Agent[/bold cyan]")

    mode = state.get("mode", "local")
    failures = state.get("failures", [])

    if not failures:
        console.print("[dim]No failures to score[/dim]")
        return state

    if mode == "local":
        history_map = _build_local_history(state)
    else:
        history_map = _fetch_github_history(state)

    used_fallback = state.get("used_fallbacks", [])
    for f in failures:
        history = history_map.get(f["name"], [])
        if not history:
            history = history_map.get(_short_name(f["name"]), [])
        if not history:
            # Fallback: assume 100% failure (we have at least one observed failure)
            history = [False]
            console.print(f"[yellow]⚠ No history for {f['name']}, defaulting to [False][/yellow]")
            used_fallback.append(f"no_history:{f['name']}")

        f["run_history"] = history
        f["flake_score"] = sum(history) / len(history) if history else 0.0
        f["history_source"] = "pytest-local-loop" if mode == "local" else "github-actions"

        bar = _make_bar(history)
        console.print(
            f"   [yellow]•[/yellow] {f['name']:50s} {bar}  "
            f"[bold]{f['flake_score']:.0%}[/bold] pass rate"
        )

    state["used_fallbacks"] = used_fallback
    state["failures"] = failures
    return state


def _build_local_history(state: FlakeHunterState) -> dict[str, list[bool]]:
    """Run pytest N times in sample_project, record pass/fail per test."""
    project_path = Path(state.get("sample_project_path") or SAMPLE_PROJECT_PATH)
    cache_file = CACHE_DIR / "run_history.json"

    if cache_file.exists():
        console.print(f"[dim]→ Using cached history from {cache_file.name}[/dim]")
        try:
            return json.loads(cache_file.read_text())
        except Exception:
            pass

    console.print(
        f"[dim]→ Running pytest {FLAKE_HISTORY_RUNS}× in {project_path.name}/ "
        f"to build authentic flake history…[/dim]"
    )

    history: dict[str, list[bool]] = {}
    for i in range(FLAKE_HISTORY_RUNS):
        results_xml = project_path / f".run_{i}.xml"
        cmd = [
            sys.executable, "-m", "pytest",
            "--junitxml", str(results_xml),
            "-q", "--no-header", "--tb=no",
        ]
        proc = subprocess.run(
            cmd, cwd=project_path, capture_output=True, text=True, timeout=120,
        )

        try:
            run_failures = {f["name"] for f in parse_junit_xml(results_xml)}
            # Read all testcases from the xml to record pass/fail per test
            all_tests = _all_test_names(results_xml)
            for test_name in all_tests:
                history.setdefault(test_name, []).append(test_name not in run_failures)
        except Exception as e:
            logger.warning(f"Run {i} parse failed: {e}")
        finally:
            results_xml.unlink(missing_ok=True)

        sys.stdout.write(f"\r   [progress] {i+1}/{FLAKE_HISTORY_RUNS} runs complete")
        sys.stdout.flush()
    console.print()  # newline after progress

    try:
        cache_file.write_text(json.dumps(history, indent=2))
    except Exception as e:
        logger.warning(f"Could not cache history: {e}")

    return history


def _all_test_names(xml_path: Path) -> list[str]:
    import xml.etree.ElementTree as ET
    tree = ET.parse(xml_path)
    root = tree.getroot()
    suites = root.findall("testsuite") if root.tag == "testsuites" else [root]
    names = []
    for s in suites:
        for case in s.findall("testcase"):
            classname = case.get("classname", "")
            name = case.get("name", "")
            file_attr = case.get("file", "") or classname.replace(".", "/") + ".py"
            names.append(f"{file_attr}::{name}")
    return names


def _fetch_github_history(state: FlakeHunterState) -> dict[str, list[bool]]:
    """Best-effort: query GitHub Actions for recent workflow runs of the failing test's workflow."""
    if not GITHUB_ENABLED:
        console.print("[yellow]⚠ GITHUB_TOKEN unset — falling back to single-failure history[/yellow]")
        state.setdefault("used_fallbacks", []).append("github_history -> empty")
        return {}

    try:
        from flakehunter.tools.github_client import GitHubClient
        gh = GitHubClient()
        owner = state["repo_owner"]
        repo = state["repo_name"]
        run_id = state["run_id"]
        run = gh.get_workflow_run(owner, repo, run_id)
        workflow_id = run.workflow_id

        # Get recent runs of this workflow; use overall success/fail as proxy per test
        history = gh.get_test_run_history(owner, repo, workflow_id, "", FLAKE_HISTORY_RUNS)
        if not history:
            state.setdefault("used_fallbacks", []).append("github_history -> empty")
            return {}

        console.print(f"[green]✓ Pulled {len(history)} recent run conclusions from GitHub[/green]")
        # Apply same workflow-wide history to every failing test (best-effort proxy)
        result = {}
        for f in state.get("failures", []):
            result[f["name"]] = history
        return result
    except Exception as e:
        console.print(f"[red]✗ GitHub history fetch failed: {e}[/red]")
        state.setdefault("used_fallbacks", []).append("github_history -> empty")
        return {}


def _make_bar(history: list[bool]) -> str:
    return "".join("[green]●[/green]" if r else "[red]●[/red]" for r in history)


def _short_name(full_name: str) -> str:
    return full_name.split("::")[-1]
