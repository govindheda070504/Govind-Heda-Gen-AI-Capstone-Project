"""Offline demo: runs the REAL graph, tracer and CLI driver, but with the
scripted fake LLM from tests/fakes.py instead of OpenAI. No API key needed.

It writes sample traces to traces/offline_demo/. These show the workflow
mechanics (critic rejection, approval pause, execution, verification).
For real LLM reasoning, run main.py with your OpenAI key.

    python demo_offline.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tests"))

from fakes import ScriptedLLM  # noqa: E402

import main  # noqa: E402
from src.config import load_settings  # noqa: E402
from src.graph import build_graph, open_checkpointer, thread_config  # noqa: E402
from src.tracing import Tracer  # noqa: E402

DESCRIPTION = ("Employees in VLAN 10 cannot access application servers in VLAN 20. "
               "Devices inside each VLAN can talk to each other.")

DEMOS = [
    ("INC-1001", "inc1001_scenario.json", True, "approve the trunk fix"),
    ("INC-1001-REJECTED", "inc1001_scenario.json", False, "human rejects the change"),
    ("INC-1002", "inc1002_scenario.json", True, "different fault, different tool path"),
    ("INC-1003", "inc1003_scenario.json", True, "fix applied but verification fails"),
]


def run() -> None:
    settings = load_settings()
    out = ROOT / "traces" / "offline_demo"
    shutil.rmtree(out, ignore_errors=True)
    settings.trace_dir = out
    settings.runtime_dir = out / "runtime"
    settings.checkpoint_db = out / "offline_demo_checkpoints.sqlite"
    saver = open_checkpointer(settings.checkpoint_db)
    for incident, scenario, approve, label in DEMOS:
        main.console.rule(f"[bold magenta]OFFLINE DEMO (scripted LLM): {incident} - {label}")
        tracer = Tracer(out, incident, console=main.console)
        app = build_graph(settings, ScriptedLLM(), checkpointer=saver, emit=tracer.event)
        first = {"incident_id": incident, "description": DESCRIPTION,
                 "scenario_file": str(ROOT / "data" / "scenarios" / scenario)}
        main.drive(app, thread_config(incident), first, main.auto_decider(approve), tracer)
    shutil.rmtree(settings.runtime_dir, ignore_errors=True)
    saver.conn.close()
    settings.checkpoint_db.unlink(missing_ok=True)


if __name__ == "__main__":
    run()
