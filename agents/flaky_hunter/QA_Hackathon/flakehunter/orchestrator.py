"""LangGraph Orchestrator — wires the FlakeHunter pipeline together.

Flow:
  orchestrator
    └─▶ log_parser
        └─▶ flake_scorer
            └─▶ git_blamer
                └─▶ classifier
                    └─▶ router (branches by classification mix)
                          ├─ patch_suggester ─▶ pr_commenter ─┐
                          ├─ jira_reporter ───────────────────┤
                          └─ slack_notifier ──────────────────┤
                                                              ▼
                                                        slack_summary
                                                              ▼
                                                            END
"""
import logging
from datetime import datetime
from rich.console import Console
from langgraph.graph import StateGraph, END
from flakehunter.state import FlakeHunterState

from flakehunter.agents.log_parser import log_parser_node
from flakehunter.agents.flake_scorer import flake_scorer_node
from flakehunter.agents.git_blamer import git_blamer_node
from flakehunter.agents.classifier import classifier_node
from flakehunter.agents.patch_suggester import patch_suggester_node
from flakehunter.agents.pr_commenter import pr_commenter_node
from flakehunter.agents.jira_reporter import jira_reporter_node
from flakehunter.agents.slack_notifier import slack_notifier_node, slack_summary_node

logger = logging.getLogger(__name__)
console = Console()


def orchestrator_node(state: FlakeHunterState) -> FlakeHunterState:
    """Initial planning step."""
    console.rule("[bold green]🎯 Orchestrator — Planning Run[/bold green]")
    state["start_time"] = datetime.now().isoformat()
    state.setdefault("errors", [])
    state.setdefault("used_fallbacks", [])
    state.setdefault("failures", [])
    state.setdefault("current_index", 0)

    mode = state.get("mode", "local")
    console.print(f"[dim]Mode:[/dim] [bold]{mode}[/bold]")
    if mode == "local":
        console.print(f"[dim]Target:[/dim] {state.get('sample_project_path')}")
        console.print(f"[dim]JUnit XML:[/dim] {state.get('junit_xml_path')}")
    else:
        console.print(f"[dim]Run URL:[/dim] {state.get('github_run_url')}")

    console.print(
        "\n[bold]Plan:[/bold]\n"
        "  1. Parse JUnit XML to extract failing tests\n"
        "  2. Build run-history (pytest 20× locally OR GitHub Actions API)\n"
        "  3. Git-blame the failing test files\n"
        "  4. LLM classifies each failure → flaky | real_regression | env_issue\n"
        "  5. Branch on classification:\n"
        "       • flaky          → generate @pytest.mark.flaky patch + comment on PR\n"
        "       • real_regression→ file Jira bug, assign to commit author\n"
        "       • env_issue      → escalate to #qa-alerts (Slack)\n"
        "  6. Post final Slack summary\n"
    )
    return state


def route_after_classifier(state: FlakeHunterState):
    """Always route through every action node — each node self-skips if no relevant failures."""
    if not state.get("failures"):
        return "slack_summary"
    return "patch_suggester"


def route_after_log_parser(state: FlakeHunterState):
    if not state.get("failures"):
        return "slack_summary"
    return "flake_scorer"


def build_graph():
    graph = StateGraph(FlakeHunterState)

    graph.add_node("orchestrator", orchestrator_node)
    graph.add_node("log_parser", log_parser_node)
    graph.add_node("flake_scorer", flake_scorer_node)
    graph.add_node("git_blamer", git_blamer_node)
    graph.add_node("classifier", classifier_node)
    graph.add_node("patch_suggester", patch_suggester_node)
    graph.add_node("pr_commenter", pr_commenter_node)
    graph.add_node("jira_reporter", jira_reporter_node)
    graph.add_node("slack_notifier", slack_notifier_node)
    graph.add_node("slack_summary", slack_summary_node)

    graph.set_entry_point("orchestrator")

    graph.add_edge("orchestrator", "log_parser")

    graph.add_conditional_edges(
        "log_parser",
        route_after_log_parser,
        {"flake_scorer": "flake_scorer", "slack_summary": "slack_summary"},
    )

    graph.add_edge("flake_scorer", "git_blamer")
    graph.add_edge("git_blamer", "classifier")

    graph.add_conditional_edges(
        "classifier",
        route_after_classifier,
        {"patch_suggester": "patch_suggester", "slack_summary": "slack_summary"},
    )

    # Action fan-out (each node no-ops if its slice has no matching failures)
    graph.add_edge("patch_suggester", "pr_commenter")
    graph.add_edge("pr_commenter", "jira_reporter")
    graph.add_edge("jira_reporter", "slack_notifier")
    graph.add_edge("slack_notifier", "slack_summary")
    graph.add_edge("slack_summary", END)

    return graph.compile()
