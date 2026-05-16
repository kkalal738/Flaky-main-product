"""Log Parser Agent — extracts failing tests from JUnit XML."""
import logging
from rich.console import Console
from flakehunter.state import FlakeHunterState
from flakehunter.tools.junit_parser import parse_junit_xml

logger = logging.getLogger(__name__)
console = Console()


def log_parser_node(state: FlakeHunterState) -> FlakeHunterState:
    console.rule("[bold cyan]🪵 Log Parser Agent[/bold cyan]")
    console.print("[dim]→ Parsing JUnit XML to extract failing tests…[/dim]")

    xml_path = state.get("junit_xml_path")
    if not xml_path:
        msg = "No JUnit XML path provided"
        console.print(f"[red]✗ {msg}[/red]")
        state.setdefault("errors", []).append(msg)
        state["failures"] = []
        return state

    try:
        failures = parse_junit_xml(xml_path)
        state["failures"] = failures
        console.print(f"[green]✓ Found {len(failures)} failing test(s):[/green]")
        for f in failures:
            console.print(f"   [yellow]•[/yellow] {f['name']} [dim]({f['error_type']})[/dim]")
    except Exception as e:
        logger.exception("Log parser failed")
        state.setdefault("errors", []).append(f"log_parser: {e}")
        state["failures"] = []
        console.print(f"[red]✗ Parser failed: {e}[/red]")

    return state
