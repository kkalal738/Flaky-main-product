"""FlakeHunter CLI — `python flakehunter.py analyze --local | --github <url>`."""
import argparse
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Force UTF-8 output on Windows so emoji / box-drawing chars render
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from rich.console import Console
from rich.logging import RichHandler

from flakehunter.config import SAMPLE_PROJECT_PATH, CACHE_DIR
from flakehunter.state import FlakeHunterState
from flakehunter.orchestrator import build_graph

console = Console(force_terminal=True, legacy_windows=False)


def setup_logging(verbose: bool):
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[RichHandler(console=console, show_path=False, show_time=False)],
    )


def banner():
    console.print(
        "[bold cyan]\n"
        "╔══════════════════════════════════════════════════════════════╗\n"
        "║              🪝 FlakeHunter — CI Failure Triage              ║\n"
        "║   Auto-classifies failures, files Jira bugs, comments PRs    ║\n"
        "╚══════════════════════════════════════════════════════════════╝\n"
        "[/bold cyan]"
    )


def cmd_analyze(args):
    banner()

    if args.local:
        return _run_local(args)
    elif args.github:
        return _run_github(args)
    else:
        console.print("[red]Must specify --local or --github <run-url>[/red]")
        return 1


def _run_local(args):
    console.print("[bold]Mode:[/bold] LOCAL (sample_project/)\n")

    project = Path(args.project) if args.project else SAMPLE_PROJECT_PATH
    if not project.exists():
        console.print(f"[red]Sample project not found at {project}[/red]")
        return 1

    # Step 1: run pytest once to generate the "current failing" JUnit XML
    junit_xml = project / "results.xml"
    console.print(f"[dim]→ Running pytest in {project.name}/ to capture current failures…[/dim]")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest",
         "--junitxml", str(junit_xml),
         "-q", "--no-header"],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Don't fail on non-zero exit — we EXPECT failures here.
    console.print(f"[dim]   pytest exit code: {proc.returncode}[/dim]")
    if not junit_xml.exists():
        console.print(f"[red]pytest didn't produce {junit_xml}[/red]")
        console.print(proc.stderr)
        return 1

    # Clear flake-history cache if requested
    if args.fresh_history:
        cache_file = CACHE_DIR / "run_history.json"
        cache_file.unlink(missing_ok=True)
        console.print("[dim]   cleared cached flake history[/dim]\n")

    initial_state: FlakeHunterState = {
        "mode": "local",
        "sample_project_path": str(project),
        "junit_xml_path": str(junit_xml),
        "failures": [],
        "current_index": 0,
        "errors": [],
        "used_fallbacks": [],
    }

    graph = build_graph()
    final_state = graph.invoke(initial_state)
    _print_done(final_state)
    return 0


def _run_github(args):
    console.print(f"[bold]Mode:[/bold] GITHUB ({args.github})\n")

    from flakehunter.tools.github_client import GitHubClient
    from flakehunter.config import GITHUB_ENABLED

    if not GITHUB_ENABLED:
        console.print("[red]GITHUB_TOKEN not set — cannot run --github mode[/red]")
        return 1

    try:
        owner, repo, run_id = GitHubClient.parse_run_url(args.github)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        return 1

    console.print(f"[dim]→ Repo: {owner}/{repo}  Run: {run_id}[/dim]")
    gh = GitHubClient()

    # Try to download a JUnit-XML artifact
    console.print("[dim]→ Downloading test-results artifact from run…[/dim]")
    artifact_bytes = gh.download_artifact(owner, repo, run_id, "test")
    if not artifact_bytes:
        console.print(
            "[red]Could not find a test-results artifact for that run.[/red]\n"
            "[dim]The workflow must upload a JUnit XML artifact named like 'test-results'.[/dim]\n"
            "[dim]Falling back to sample_project for the demo flow.[/dim]"
        )
        return _run_local(args)

    # Extract artifact zip → junit XML
    tmpdir = Path(tempfile.mkdtemp(prefix="flakehunter_"))
    zip_path = tmpdir / "artifact.zip"
    zip_path.write_bytes(artifact_bytes)
    shutil.unpack_archive(str(zip_path), str(tmpdir))
    xml_candidates = list(tmpdir.rglob("*.xml"))
    if not xml_candidates:
        console.print("[red]Artifact downloaded but no XML inside[/red]")
        return 1
    junit_xml = xml_candidates[0]
    console.print(f"[green]✓ Extracted JUnit XML: {junit_xml.name}[/green]\n")

    pr_number = gh.get_pr_for_run(owner, repo, run_id)
    if pr_number:
        console.print(f"[dim]   linked PR: #{pr_number}[/dim]")

    initial_state: FlakeHunterState = {
        "mode": "github",
        "github_run_url": args.github,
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

    graph = build_graph()
    final_state = graph.invoke(initial_state)
    _print_done(final_state)
    return 0


def _print_done(state):
    console.print()
    console.rule("[bold green]✓ FlakeHunter run complete[/bold green]")


def main():
    parser = argparse.ArgumentParser(prog="flakehunter", description="AI-powered CI failure triage")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_analyze = sub.add_parser("analyze", help="Triage failing tests")
    grp = p_analyze.add_mutually_exclusive_group(required=True)
    grp.add_argument("--local", action="store_true", help="Use bundled sample_project/")
    grp.add_argument("--github", metavar="RUN_URL",
                     help="https://github.com/owner/repo/actions/runs/<id>")
    p_analyze.add_argument("--project", help="Override sample project path", default=None)
    p_analyze.add_argument("--fresh-history", action="store_true",
                           help="Clear cached flake history and rebuild")
    p_analyze.add_argument("-v", "--verbose", action="store_true")
    p_analyze.set_defaults(func=cmd_analyze)

    args = parser.parse_args()
    setup_logging(args.verbose)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
