"""PR Commenter Agent — posts a comment on the relevant GitHub PR for flaky tests."""
import logging
from pathlib import Path
from rich.console import Console
from flakehunter.state import FlakeHunterState
from flakehunter.config import (
    GITHUB_ENABLED, DEMO_REPO, DEMO_PR, PR_COMMENT_BACKUP,
)

logger = logging.getLogger(__name__)
console = Console()


def pr_commenter_node(state: FlakeHunterState) -> FlakeHunterState:
    failures = state.get("failures", [])
    flaky = [f for f in failures if f.get("classification") == "flaky"]
    if not flaky:
        return state

    console.rule("[bold cyan]💬 PR Commenter Agent[/bold cyan]")

    # Resolve PR target
    owner, repo_name, pr_number = _resolve_pr_target(state)

    for f in flaky:
        body = _build_comment(f)

        if owner and repo_name and pr_number and GITHUB_ENABLED:
            try:
                from flakehunter.tools.github_client import GitHubClient
                gh = GitHubClient()
                comment_url = gh.comment_on_pr(owner, repo_name, pr_number, body)
                if comment_url:
                    f["action_taken"] = "pr_comment"
                    f["action_artifact"] = comment_url
                    console.print(f"[green]✓ Commented on PR #{pr_number}: {comment_url}[/green]")
                    continue
                else:
                    state.setdefault("used_fallbacks", []).append(f"pr_comment_fail:{f['name']}")
            except Exception as e:
                logger.warning(f"PR comment failed: {e}")
                state.setdefault("used_fallbacks", []).append(f"pr_comment_exception:{f['name']}")

        # Fallback: save locally
        _save_local(body)
        f["action_taken"] = "pr_comment_local"
        f["action_artifact"] = str(PR_COMMENT_BACKUP)
        console.print(f"[yellow]⚠ PR target not available — saved comment to {PR_COMMENT_BACKUP.name}[/yellow]")

    state["failures"] = failures
    return state


def _resolve_pr_target(state: FlakeHunterState) -> tuple[str | None, str | None, int | None]:
    mode = state.get("mode", "local")
    if mode == "github":
        owner = state.get("repo_owner")
        repo = state.get("repo_name")
        pr = state.get("pr_number")
        return owner, repo, pr

    # local mode: optionally use FLAKEHUNTER_DEMO_REPO env vars
    if DEMO_REPO and DEMO_PR:
        try:
            owner, repo = DEMO_REPO.split("/", 1)
            return owner, repo, int(DEMO_PR)
        except Exception:
            return None, None, None
    return None, None, None


def _build_comment(f) -> str:
    history = f.get("run_history") or []
    pass_count = sum(history)
    total = len(history)
    history_str = "".join("✅" if r else "❌" for r in history)

    return (
        f"## 🤖 FlakeHunter: detected flaky test\n\n"
        f"**Test:** `{f['name']}`\n\n"
        f"**Classification:** `flaky` "
        f"(confidence {f.get('classification_confidence', 0):.0%}, "
        f"via {f.get('classification_source', 'claude')})\n\n"
        f"**Reasoning:** {f.get('classification_reasoning', '')}\n\n"
        f"**Flake history (last {total} runs):** {pass_count}/{total} passed\n"
        f"`{history_str}`\n\n"
        f"**Suggested patch** — add `@pytest.mark.flaky(reruns=3)`:\n\n"
        f"```diff\n{f.get('suggested_patch', '')}\n```\n\n"
        f"_Posted automatically by FlakeHunter. Reply `/disagree` to overrule._\n"
    )


def _save_local(body: str):
    PR_COMMENT_BACKUP.parent.mkdir(exist_ok=True)
    with PR_COMMENT_BACKUP.open("a", encoding="utf-8") as fp:
        fp.write(body + "\n\n---\n\n")
