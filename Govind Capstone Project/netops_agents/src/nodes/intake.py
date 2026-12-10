"""Intake node: start a new incident.

Copies the chosen scenario file into a private "runtime" simulator file
for this incident, so two incidents never share (or damage) each other's network.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Callable

from src.config import Settings
from src.state import new_counts


def runtime_path(settings: Settings, incident_id: str) -> Path:
    safe_id = re.sub(r"[^A-Za-z0-9_\-]", "_", incident_id)
    return settings.runtime_dir / f"network_state_{safe_id}.json"


def build_intake(settings: Settings, emit: Callable[..., None]) -> Callable[[dict], dict]:
    def intake(state: dict[str, Any]) -> dict[str, Any]:
        incident_id = state["incident_id"].strip()
        description = state["description"].strip()
        if not incident_id or not description:
            raise ValueError("incident_id and description are required")
        scenario = Path(state.get("scenario_file") or settings.scenario_file)
        target = runtime_path(settings, incident_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(scenario, target)
        emit("intake", incident_id=incident_id, description=description, simulator_path=str(target))
        return {
            "incident_id": incident_id,
            "description": description,
            "scenario_file": str(scenario),
            "simulator_path": str(target),
            "plan": [],
            "evidence": [],
            "current_report": None,
            "research_phase": "research",
            "review_score": 0,
            "review_feedback": "",
            "missing_evidence": [],
            "critical_issues": [],
            "review_approved": False,
            "attempt_count": 1,
            "tool_call_counts": new_counts(),
            "escalated": False,
            "proposed_action": None,
            "approval": None,
            "execution_result": None,
            "verification_result": None,
            "final_status": "",
            "final_report": "",
        }

    return intake
