"""The ONE tool that can change the simulated network.

It is not in the tool registry, so no LLM can ever see or call it.
Only the executor node imports it, after a human approved the exact change.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.simulator import NetworkSimulator, SimulatorError, change_hash


def apply_simulated_change(
    simulator_path: Path, change: dict[str, Any], approval: dict[str, Any] | None
) -> dict[str, Any]:
    """Apply an approved change to the local simulator file. Never raises."""
    try:
        record = NetworkSimulator(simulator_path).apply_change(change, approval)
    except SimulatorError as exc:
        return {"status": "REFUSED", "reason": str(exc), "idempotency_key": change_hash(change)}
    return {"status": "EXECUTED", "record": record, "idempotency_key": record["idempotency_key"]}
