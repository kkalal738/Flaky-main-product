"""Slack Notifier Agent — simulated Slack message block printed to console."""
from datetime import datetime
from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from flakehunter.state import FlakeHunterState

console = Console()


def slack_notifier_node(state: FlakeHunterState) -> FlakeHunterState:
    """Per-failure env-issue escalation OR final summary message."""
    failures = state.get("failures", [])

    # Per-failure env_issue alerts
    env_issues = [f for f in failures if f.get("classification") == "env_issue"
                  and not f.get("action_taken")]
    for f in env_issues:
        _post_env_alert(f)
        f["action_taken"] = "slack_alert"
        f["action_artifact"] = "simulated-slack://#qa-alerts"

    state["failures"] = failures
    return state


def slack_summary_node(state: FlakeHunterState) -> FlakeHunterState:
    """Final summary message at end of pipeline."""
    console.rule("[bold cyan]📣 Slack Notifier — Final Summary[/bold cyan]")
    failures = state.get("failures", [])

    summary = {"flaky": 0, "real_regression": 0, "env_issue": 0, "unknown": 0}
    for f in failures:
        cls = f.get("classification") or "unknown"
        summary[cls] = summary.get(cls, 0) + 1
    state["summary"] = summary
    state["end_time"] = datetime.now().isoformat()

    flaky_artifacts = [f for f in failures if f.get("classification") == "flaky"]
    reg_artifacts = [f for f in failures if f.get("classification") == "real_regression"]
    env_artifacts = [f for f in failures if f.get("classification") == "env_issue"]

    body = Text()
    body.append("FlakeHunter triage complete\n", style="bold")
    body.append(f"Processed {len(failures)} CI failure(s)\n\n")
    body.append(f"  🟡 {summary['flaky']} flaky", style="yellow")
    body.append(f"     → PR comments + @pytest.mark.flaky patches suggested\n")
    body.append(f"  🔴 {summary['real_regression']} real regression(s)", style="red")
    body.append(f" → Jira tickets filed\n")
    body.append(f"  🟣 {summary['env_issue']} env issue(s)", style="magenta")
    body.append(f"     → Escalated to #qa-alerts\n\n")

    if reg_artifacts:
        body.append("Jira tickets created:\n", style="bold")
        for f in reg_artifacts:
            body.append(f"  • {f.get('action_artifact', '?')}: {f['name']}\n")
        body.append("\n")

    if flaky_artifacts:
        body.append("PR comments posted:\n", style="bold")
        for f in flaky_artifacts:
            body.append(f"  • {f['name']} → {f.get('action_artifact', 'local backup')}\n")
        body.append("\n")

    fallbacks = state.get("used_fallbacks", [])
    if fallbacks:
        body.append(f"Fallbacks engaged: {len(fallbacks)}\n", style="dim")
        for fb in fallbacks[:5]:
            body.append(f"  · {fb}\n", style="dim")

    console.print(Panel(body, border_style="green", title="📬 #qa-alerts (simulated Slack)"))
    return state


def _post_env_alert(f):
    text = Text()
    text.append("⚠️  Env issue detected\n", style="bold magenta")
    text.append(f"Test: {f['name']}\n")
    text.append(f"Error: {f.get('error_type', '')}: {f.get('error_message', '')}\n")
    text.append(f"\nThis is not a code defect. Investigate the test environment / infra.\n", style="dim")
    text.append(f"Suggested owner: {f.get('suspect_commit_author', 'unknown')}\n", style="dim")
    console.print(Panel(text, border_style="magenta", title="📬 #qa-alerts (simulated Slack)"))
