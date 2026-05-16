"""Git Blamer Agent — finds the last commit touching each failing test file."""
import logging
import subprocess
from pathlib import Path
from rich.console import Console
from flakehunter.state import FlakeHunterState
from flakehunter.config import GITHUB_ENABLED, SAMPLE_PROJECT_PATH

logger = logging.getLogger(__name__)
console = Console()


def git_blamer_node(state: FlakeHunterState) -> FlakeHunterState:
    console.rule("[bold cyan]🔍 Git Blamer Agent[/bold cyan]")
    failures = state.get("failures", [])
    if not failures:
        return state

    mode = state.get("mode", "local")

    for f in failures:
        file_path = f.get("file_path", "")
        if not file_path:
            continue

        if mode == "github":
            commit_info = _blame_via_github(state, file_path)
        else:
            commit_info = _blame_via_local_git(file_path)

        if commit_info:
            f["suspect_commit_sha"] = commit_info.get("sha", "")[:8]
            f["suspect_commit_author"] = commit_info.get("author_name", "unknown")
            f["suspect_commit_author_email"] = commit_info.get("author_email", "")
            f["suspect_commit_message"] = commit_info.get("message", "").split("\n")[0]
            f["suspect_commit_date"] = commit_info.get("date", "")
            console.print(
                f"   [yellow]•[/yellow] {f['name']:50s} → "
                f"[bold]{f['suspect_commit_sha']}[/bold] by "
                f"[cyan]{f['suspect_commit_author']}[/cyan]"
            )
        else:
            f["suspect_commit_author"] = "unknown"
            console.print(f"   [dim]• {f['name']}: no commit info available[/dim]")
            state.setdefault("used_fallbacks", []).append(f"git_blame -> unknown:{f['name']}")

    state["failures"] = failures
    return state


def _blame_via_github(state: FlakeHunterState, file_path: str) -> dict | None:
    if not GITHUB_ENABLED:
        return None
    try:
        from flakehunter.tools.github_client import GitHubClient
        gh = GitHubClient()
        return gh.get_last_commit_for_file(
            state["repo_owner"], state["repo_name"], file_path
        )
    except Exception as e:
        logger.warning(f"GitHub blame failed: {e}")
        return None


def _blame_via_local_git(file_path: str) -> dict | None:
    """Try local git log first; if not in a repo, fall back to a deterministic mock."""
    project_root = SAMPLE_PROJECT_PATH
    full_path = project_root / file_path
    if not full_path.exists():
        # try relative to project_root parent
        full_path = project_root.parent / file_path

    try:
        proc = subprocess.run(
            ["git", "log", "-1", "--format=%H%n%an%n%ae%n%aI%n%s", "--", str(full_path)],
            cwd=full_path.parent,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = proc.stdout.strip().split("\n")
            if len(parts) >= 5:
                return {
                    "sha": parts[0],
                    "author_name": parts[1],
                    "author_email": parts[2],
                    "date": parts[3],
                    "message": parts[4],
                }
    except (subprocess.SubprocessError, FileNotFoundError):
        pass

    # Deterministic mock for demo (when sample_project isn't in git)
    mocks = {
        "tests/test_payment_flaky.py": {
            "sha": "a1b2c3d4e5f6",
            "author_name": "Alice Chen",
            "author_email": "alice.chen@example.com",
            "date": "2026-05-14T10:23:00Z",
            "message": "Add randomized check for new payment flow",
        },
        "tests/test_timing_flaky.py": {
            "sha": "b2c3d4e5f6a1",
            "author_name": "Bob Patel",
            "author_email": "bob.patel@example.com",
            "date": "2026-05-13T15:45:00Z",
            "message": "Tighten timeout in payment timing test",
        },
        "tests/test_regression.py": {
            "sha": "c3d4e5f6a1b2",
            "author_name": "Carol Smith",
            "author_email": "carol.smith@example.com",
            "date": "2026-05-15T09:12:00Z",
            "message": "Refactor calculate_total (broke addition vs multiplication)",
        },
        "tests/test_env_issue.py": {
            "sha": "d4e5f6a1b2c3",
            "author_name": "Dan Wright",
            "author_email": "dan.wright@example.com",
            "date": "2026-05-12T14:00:00Z",
            "message": "Add config file loader (requires /tmp/flakehunter_missing_config.yaml)",
        },
    }
    return mocks.get(file_path)
