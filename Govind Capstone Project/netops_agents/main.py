"""Agentic Network Troubleshooting Assistant - terminal app.

Commands:
  python main.py run --incident INC-1001 --description "..." [--scenario FILE] [--reset]
  python main.py resume --incident INC-1001
  python main.py show-state --incident INC-1001 [--json]
  python main.py list-threads

Test-only flags (never the default): --auto-approve, --auto-reject
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

from langgraph.types import Command
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from src.config import PROJECT_ROOT, Settings, load_settings, openai_key_present
from src.graph import build_graph, open_checkpointer, thread_config
from src.nodes.intake import runtime_path
from src.tracing import Tracer

console = Console()

# Name recorded as the human approver in traces and reports.
APPROVER_NAME = "govind"

NO_KEY_MESSAGE = (
    "Add your key to .env, then run:\n"
    "  cd {root}\n"
    "  source .venv/bin/activate\n"
    '  python main.py run --incident INC-1001 --description "Employees in VLAN 10 cannot access '
    'application servers in VLAN 20. Devices inside each VLAN can talk to each other."'
)


class _NoLLM:
    """Placeholder for commands that only read saved state and never call a model."""

    def bind_tools(self, *args, **kwargs):
        return self

    def with_structured_output(self, *args, **kwargs):
        return self

    def invoke(self, *args, **kwargs):
        raise RuntimeError("This command does not call the LLM.")


# --------------------------------------------------------------------- approval
def ask_human(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Show the exact change and ask y/n. Returns None if the human wants to stop for now."""
    change = payload["change"]
    body = (
        f"[bold]Change request:[/] {change['change_request_id']}\n"
        f"[bold]Device / interface:[/] {change['device']} {change['interface']}\n"
        f"[bold]Action:[/] {change['action']}   [bold]VLAN:[/] {change.get('vlan')}   "
        f"[bold]Preserve existing:[/] {change['preserve_existing']}\n"
        f"[bold]Reason:[/] {change['reason']}\n"
        f"[bold]Evidence:[/] {', '.join(change['evidence_ids'])}\n"
        f"[bold]Commands (simulator only):[/]\n" + "\n".join(f"    {line}" for line in payload["cli_preview"]) +
        f"\n[bold]Critic score:[/] {payload.get('critic_score')}\n"
        f"[bold]Change hash:[/] {payload['hash']}"
    )
    console.print(Panel(body, title="HUMAN APPROVAL REQUIRED", border_style="bold yellow"))
    try:
        answer = Prompt.ask("Apply this exact change to the SIMULATOR?", choices=["y", "n"])
    except (EOFError, KeyboardInterrupt):
        return None
    comment = "approved at terminal" if answer == "y" else "rejected at terminal"
    return {"approved": answer == "y", "approved_by": APPROVER_NAME, "hash": payload["hash"], "comment": comment}


def auto_decider(approve: bool) -> Callable[[dict], dict]:
    def decide(payload: dict[str, Any]) -> dict[str, Any]:
        label = "AUTO-APPROVE" if approve else "AUTO-REJECT"
        console.print(f"[bold magenta]{label} (test-only flag) for {payload['change']['change_request_id']}[/]")
        return {"approved": approve, "approved_by": f"{label.lower()}-test-flag", "hash": payload["hash"],
                "comment": "test-only flag"}
    return decide


# ------------------------------------------------------------------------ driver
def pending_interrupts(app, cfg) -> list:
    snapshot = app.get_state(cfg)
    return [i for task in snapshot.tasks for i in task.interrupts]


def drive(app, cfg, first_input: Any, decide: Callable, tracer: Tracer) -> None:
    """Run the graph; whenever it pauses for approval, ask and resume."""
    if first_input is not False:
        app.invoke(first_input, cfg)
    while True:
        interrupts = pending_interrupts(app, cfg)
        if not interrupts:
            break
        decision = decide(interrupts[0].value)
        if decision is None:
            console.print("[yellow]Paused. The state is saved. Continue later with:[/] "
                          f"python main.py resume --incident {cfg['configurable']['thread_id']}")
            return
        app.invoke(Command(resume=decision), cfg)
    values = app.get_state(cfg).values
    if values.get("final_report"):
        path = tracer.save_final_report(values["final_report"])
        console.print(f"[bold green]Final status: {values['final_status']}[/]  Report saved to {path}")
        console.print(f"[dim]Trace file: {tracer.trace_file}[/]")


def make_app(settings: Settings, tracer: Tracer | None, need_llm: bool):
    saver = open_checkpointer(settings.checkpoint_db)
    if need_llm:
        from src.llm import make_chat_model  # imported here so read-only commands work without a key
        llm = make_chat_model(settings)
    else:
        llm = _NoLLM()
    app = build_graph(settings, llm, checkpointer=saver, emit=tracer.event if tracer else None)
    return app, saver


def choose_decider(args) -> Callable:
    if args.auto_approve and args.auto_reject:
        sys.exit("Use only one of --auto-approve / --auto-reject.")
    if args.auto_approve:
        return auto_decider(True)
    if args.auto_reject:
        return auto_decider(False)
    return ask_human


def require_key() -> None:
    if not openai_key_present():
        console.print(Panel(NO_KEY_MESSAGE.format(root=PROJECT_ROOT), title="OpenAI key missing", border_style="red"))
        sys.exit(2)


# ---------------------------------------------------------------------- commands
def cmd_run(args, settings: Settings) -> None:
    require_key()
    if args.scenario:
        settings.scenario_file = Path(args.scenario).resolve()
    if not settings.scenario_file.exists():
        sys.exit(f"Scenario file not found: {settings.scenario_file}")
    tracer = Tracer(settings.trace_dir, args.incident, console=console)
    app, saver = make_app(settings, tracer, need_llm=True)
    cfg = thread_config(args.incident)
    if app.get_state(cfg).values:
        if not args.reset:
            sys.exit(f"Incident {args.incident} already has saved state. Use 'resume', or add --reset to start over.")
        saver.delete_thread(args.incident)
        runtime_path(settings, args.incident).unlink(missing_ok=True)
        tracer.trace_file.unlink(missing_ok=True)
        console.print(f"[yellow]Reset saved state for {args.incident}.[/]")
    first = {"incident_id": args.incident, "description": args.description,
             "scenario_file": str(settings.scenario_file)}
    drive(app, cfg, first, choose_decider(args), tracer)


def cmd_resume(args, settings: Settings) -> None:
    require_key()
    tracer = Tracer(settings.trace_dir, args.incident, console=console)
    app, _ = make_app(settings, tracer, need_llm=True)
    cfg = thread_config(args.incident)
    snapshot = app.get_state(cfg)
    if not snapshot.values:
        sys.exit(f"No saved state for {args.incident}. Start it with 'run'.")
    if not snapshot.next:
        console.print(f"[green]{args.incident} is already finished ({snapshot.values.get('final_status')}).[/]")
        console.print(snapshot.values.get("final_report", ""))
        return
    console.print(f"[cyan]Resuming {args.incident} at: {', '.join(snapshot.next)}[/]")
    # If paused for approval, drive() asks the human. Otherwise continue from the last checkpoint.
    first = False if pending_interrupts(app, cfg) else None
    drive(app, cfg, first, choose_decider(args), tracer)


def cmd_show_state(args, settings: Settings) -> None:
    app, _ = make_app(settings, None, need_llm=False)
    snapshot = app.get_state(thread_config(args.incident))
    values = snapshot.values
    if not values:
        sys.exit(f"No saved state for {args.incident}.")
    if args.json:
        printable = {k: v for k, v in values.items() if k != "messages"}
        printable["messages_count"] = len(values.get("messages", []))
        console.print_json(json.dumps(printable, default=str))
        return
    table = Table(title=f"Saved state for {args.incident}")
    table.add_column("Field", style="bold")
    table.add_column("Value")
    approval = values.get("approval") or {}
    rows = [
        ("next node(s)", ", ".join(snapshot.next) or "(finished)"),
        ("final_status", values.get("final_status") or "(not finished)"),
        ("attempt_count", str(values.get("attempt_count"))),
        ("tool_call_counts", json.dumps(values.get("tool_call_counts"))),
        ("tool_results", f"{len(values.get('tool_results', []))} recorded"),
        ("plan", "\n".join(values.get("plan") or []) or "-"),
        ("review_score", str(values.get("review_score"))),
        ("critical_issues", "\n".join(values.get("critical_issues") or []) or "-"),
        ("proposed_action", json.dumps(values.get("proposed_action"))),
        ("approval", f"{approval.get('status')} by {approval.get('approved_by')}" if approval else "-"),
        ("execution_result", (values.get("execution_result") or {}).get("status", "-")),
        ("verification", str((values.get("verification_result") or {}).get("success", "-"))),
        ("action_history", " -> ".join(h["stage"] for h in values.get("action_history", [])) or "-"),
        ("simulator_path", values.get("simulator_path", "")),
    ]
    for field, value in rows:
        table.add_row(field, value)
    console.print(table)


def cmd_list_threads(args, settings: Settings) -> None:
    app, saver = make_app(settings, None, need_llm=False)
    threads = sorted({c.config["configurable"]["thread_id"] for c in saver.list(None)})
    table = Table(title="Saved incident threads")
    table.add_column("Incident (thread_id)")
    table.add_column("Status")
    table.add_column("Next node")
    for thread in threads:
        snapshot = app.get_state(thread_config(thread))
        table.add_row(thread, snapshot.values.get("final_status") or "IN PROGRESS", ", ".join(snapshot.next) or "-")
    console.print(table if threads else "No saved threads yet.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Agentic Network Troubleshooting Assistant (simulator only)")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Start investigating a new incident")
    run.add_argument("--incident", required=True)
    run.add_argument("--description", required=True)
    run.add_argument("--scenario", help="Scenario JSON file (default: SCENARIO from .env)")
    run.add_argument("--reset", action="store_true", help="Delete saved state for this incident and start over")

    resume = sub.add_parser("resume", help="Continue an incident from its saved checkpoint")
    resume.add_argument("--incident", required=True)

    for p in (run, resume):
        p.add_argument("--auto-approve", action="store_true", help="TEST ONLY: approve without asking")
        p.add_argument("--auto-reject", action="store_true", help="TEST ONLY: reject without asking")

    show = sub.add_parser("show-state", help="Show the saved state of an incident")
    show.add_argument("--incident", required=True)
    show.add_argument("--json", action="store_true", help="Print the full state as JSON")

    sub.add_parser("list-threads", help="List all saved incidents")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    settings = load_settings()
    {"run": cmd_run, "resume": cmd_resume, "show-state": cmd_show_state,
     "list-threads": cmd_list_threads}[args.command](args, settings)


if __name__ == "__main__":
    main()
