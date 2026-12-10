"""Visible progress in the terminal + a trace file on disk.

Every important step (plan, tool call, observation, critic review,
approval, execution, verification, report) is:
1. printed nicely with the `rich` library, and
2. appended as one JSON line to traces/<incident>.trace.jsonl.

Analogy: a flight's black-box recorder plus the cabin announcements.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

# Anything that looks like an OpenAI key is masked before printing or saving.
_SECRET = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")


def redact(text: str) -> str:
    return _SECRET.sub("sk-***REDACTED***", text)


def _short(value: Any, limit: int = 1400) -> str:
    text = value if isinstance(value, str) else json.dumps(value, indent=1, default=str)
    text = redact(text)
    return text if len(text) <= limit else text[:limit] + " ...(truncated)"


class Tracer:
    def __init__(self, trace_dir: Path, incident_id: str, console: Console | None = None, quiet: bool = False):
        self.trace_dir = Path(trace_dir)
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        safe_id = re.sub(r"[^A-Za-z0-9_\-]", "_", incident_id)
        self.trace_file = self.trace_dir / f"{safe_id}.trace.jsonl"
        self.report_file = self.trace_dir / f"{safe_id}_final_report.md"
        self.console = console or Console()
        self.quiet = quiet

    # ----------------------------------------------------------------- core
    def event(self, kind: str, **data: Any) -> None:
        record = {"ts": datetime.now(timezone.utc).isoformat(), "kind": kind, **data}
        with open(self.trace_file, "a", encoding="utf-8") as handle:
            handle.write(redact(json.dumps(record, default=str)) + "\n")
        if not self.quiet:
            self._render(kind, data)

    def save_final_report(self, text: str) -> Path:
        self.report_file.write_text(redact(text), encoding="utf-8")
        return self.report_file

    # -------------------------------------------------------------- display
    def _render(self, kind: str, d: dict[str, Any]) -> None:
        c = self.console
        if kind == "intake":
            c.rule(f"[bold cyan]Incident {d['incident_id']}")
            c.print(f"[cyan]Description:[/] {d['description']}")
            c.print(f"[dim]Simulator file: {d['simulator_path']}[/]")
        elif kind == "attempt_start":
            c.rule(f"[bold]Research attempt {d['attempt']} (tool budget {d['budget']})")
        elif kind == "plan":
            steps = "\n".join(f"{i}. {s}" for i, s in enumerate(d["steps"], 1))
            c.print(Panel(f"{steps}\n\n[dim]{d.get('rationale', '')}[/]", title="Investigation plan", border_style="blue"))
        elif kind == "assistant_note":
            c.print(f"[italic dim]Researcher: {_short(d['text'], 600)}[/]")
        elif kind == "tool_call":
            c.print(f"[yellow]-> TOOL CALL[/] [bold]{d['tool']}[/] {json.dumps(d['args'])} [dim](id={d['id']})[/]")
        elif kind == "observation":
            style = "green" if d["status"] == "ok" else "red"
            c.print(Panel(_short(d["result"], 900), title=f"Observation {d['id']} [{d['status']}]", border_style=style))
        elif kind == "blocked":
            c.print(f"[bold red]BLOCKED[/] {d['tool']} (id={d['id']}): {d['reason']}")
        elif kind == "budget_exhausted":
            c.print(f"[bold magenta]Tool budget exhausted[/] ({d['reason']}). Researcher must report now.")
        elif kind == "report":
            r = d["report"]
            causes = "\n".join(f"- {x['description']} ({x['confidence']})" for x in r.get("probable_root_causes", []))
            c.print(Panel(
                f"[bold]Summary:[/] {r.get('summary')}\n[bold]Root cause(s):[/]\n{causes}\n"
                f"[bold]Evidence items:[/] {len(r.get('evidence', []))}\n"
                f"[bold]Change request:[/] {r.get('proposed_change_request_id')}\n"
                f"[bold]Proposed action:[/] {r.get('proposed_corrective_action')}",
                title=f"Researcher report (attempt {d['attempt']})", border_style="cyan"))
        elif kind == "critic":
            color = "green" if d["approved"] else "red"
            lines = [f"[bold]Score:[/] {d['score']} / threshold {d['threshold']}",
                     f"[bold]Decision (by code):[/] [{color}]{'APPROVED' if d['approved'] else 'REJECTED'}[/]"]
            if d.get("override"):
                lines.append(f"[magenta]{d['override']}[/]")
            if d["missing_evidence"]:
                lines.append("[bold]Missing evidence:[/]\n" + "\n".join(f"- {m}" for m in d["missing_evidence"]))
            if d["critical_issues"]:
                lines.append("[bold]Critical issues:[/]\n" + "\n".join(f"- {m}" for m in d["critical_issues"]))
            lines.append(f"[bold]Feedback:[/] {d['feedback']}")
            c.print(Panel("\n".join(lines), title="Critic review", border_style=color))
        elif kind == "escalation":
            c.print(Panel(d["reason"], title="ESCALATED", border_style="bold red"))
        elif kind == "approval_request":
            c.print(f"[bold yellow]Waiting for human approval of {d['change_request_id']} (hash {d['hash'][:12]}...)[/]")
        elif kind == "approval":
            color = "green" if d["status"] == "APPROVED" else "red"
            c.print(f"[{color}]Human decision: {d['status']} by {d['approved_by']}[/]")
        elif kind == "execution":
            color = "green" if d["status"] == "EXECUTED" else "red"
            c.print(Panel(_short(d["detail"], 900), title=f"Simulated change: {d['status']}", border_style=color))
        elif kind == "verification":
            table = Table(title=f"Verification: {'PASSED' if d['success'] else 'FAILED'}")
            table.add_column("Check")
            table.add_column("Result")
            for check in d["checks"]:
                table.add_row(check["name"], "[green]PASS[/]" if check["passed"] else "[red]FAIL[/]")
            c.print(table)
        elif kind == "final_report":
            c.print(Panel(Markdown(d["markdown"]), title=f"FINAL REPORT - {d['final_status']}", border_style="bold"))
        elif kind == "warning":
            c.print(f"[bold red]WARNING:[/] {d['message']}")
        else:
            c.print(f"[dim]{kind}: {_short(d, 400)}[/]")
