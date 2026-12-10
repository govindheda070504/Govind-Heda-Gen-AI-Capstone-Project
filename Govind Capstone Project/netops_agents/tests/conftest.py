"""Shared test setup. Every test gets private temp folders, so tests never
touch your real checkpoints, runtime files or traces."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from src.config import Settings  # noqa: E402
from src.graph import build_graph, thread_config  # noqa: E402

SCENARIOS = ROOT / "data" / "scenarios"
INC1001 = SCENARIOS / "inc1001_scenario.json"
INC1002 = SCENARIOS / "inc1002_scenario.json"
INC1003 = SCENARIOS / "inc1003_scenario.json"
DESCRIPTION = ("Employees in VLAN 10 cannot access application servers in VLAN 20. "
               "Devices inside each VLAN can talk to each other.")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        attempt_tool_budgets=[3, 12, 12],
        scenario_file=INC1001,
        checkpoint_db=tmp_path / "checkpoints.sqlite",
        runtime_dir=tmp_path / "runtime",
        trace_dir=tmp_path / "traces",
        knowledge_dir=ROOT / "data" / "knowledge_base",
    )


@pytest.fixture
def make_app(settings):
    """Build a graph with a fake LLM and an in-memory checkpointer."""
    def _make(llm, checkpointer=None, events=None):
        emit = (lambda kind, **d: events.append((kind, d))) if events is not None else None
        return build_graph(settings, llm, checkpointer=checkpointer or InMemorySaver(), emit=emit)
    return _make


def start(app, incident: str, scenario: Path):
    cfg = thread_config(incident)
    app.invoke({"incident_id": incident, "description": DESCRIPTION, "scenario_file": str(scenario)}, cfg)
    return cfg


def pending(app, cfg):
    return [i for t in app.get_state(cfg).tasks for i in t.interrupts]
