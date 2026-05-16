"""Jira Reporter Agent — files a bug for each real regression."""
import logging
from rich.console import Console
from rich.panel import Panel
from flakehunter.state import FlakeHunterState
from flakehunter.tools.jira_client import JiraClient

logger = logging.getLogger(__name__)
console = Console()


def jira_reporter_node(state: FlakeHunterState) -> FlakeHunterState:
    failures = state.get("failures", [])
    regressions = [f for f in failures if f.get("classification") == "real_regression"]
    if not regressions:
        return state

    console.rule("[bold cyan]🎫 Jira Reporter Agent[/bold cyan]")
    jira = JiraClient()

    for f in regressions:
        summary = f"[regression] {f['name'].split('::')[-1]} failing on main"
        description = _build_description(f)
        labels = ["flakehunter", "regression", "auto-filed"]

        ticket_id, is_real = jira.create_bug(
            summary=summary,
            description=description,
            assignee_email=f.get("suspect_commit_author_email"),
            labels=labels,
            priority="High",
        )

        if ticket_id:
            f["action_taken"] = "jira_ticket" if is_real else "jira_ticket_local"
            f["action_artifact"] = ticket_id

            if is_real:
                console.print(
                    f"[green]✓ Created Jira ticket [bold]{ticket_id}[/bold] "
                    f"assigned to [cyan]{f.get('suspect_commit_author_email', '?')}[/cyan][/green]"
                )
            else:
                console.print(
                    f"[yellow]⚠ Jira unavailable — saved as [bold]{ticket_id}[/bold] "
                    f"in findings_backup.json[/yellow]"
                )
                state.setdefault("used_fallbacks", []).append(f"jira:{f['name']}")

            preview = (
                f"[bold]{ticket_id}[/bold]  {summary}\n"
                f"[dim]assignee:[/dim] {f.get('suspect_commit_author_email', 'unassigned')}\n"
                f"[dim]priority:[/dim] High  [dim]labels:[/dim] {', '.join(labels)}"
            )
            console.print(Panel(preview, border_style="cyan", title="Jira Ticket Preview"))

    state["failures"] = failures
    return state


def _build_description(f) -> str:
    history = f.get("run_history") or []
    pass_rate = sum(history) / len(history) if history else 0.0
    return f"""h2. Failure summary

Test {{{{ {f['name']} }}}} appears to be a real regression based on FlakeHunter analysis.

h3. Evidence

* Classification: *{f.get('classification', '?')}* (confidence {f.get('classification_confidence', 0):.0%})
* Reasoning: {f.get('classification_reasoning', '')}
* Pass rate over last {len(history)} runs: {pass_rate:.0%}
* Error: {{{{ {f.get('error_type', '')} }}}}: {f.get('error_message', '')}

h3. Suspect commit

* SHA: {{{{ {f.get('suspect_commit_sha', '?')} }}}}
* Author: {f.get('suspect_commit_author', '?')} <{f.get('suspect_commit_author_email', '?')}>
* Date: {f.get('suspect_commit_date', '?')}
* Message: {f.get('suspect_commit_message', '?')}

h3. Stack trace

{{code}}
{(f.get('stack_trace') or '')[:1200]}
{{code}}

_Auto-filed by FlakeHunter. Reply with /disagree if mis-classified._
"""
