"""Simulated change executor node (plain Python, not an LLM).

Applies ONLY the exact approved change, ONLY to the local simulator file.
It refuses when: there is no approval, the approval hash does not match
the change, or the change was already applied (idempotency key).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from src.simulator import change_hash
from src.tools.privileged import apply_simulated_change


def build_executor(emit: Callable[..., None]) -> Callable:
    def executor(state: dict[str, Any]) -> dict[str, Any]:
        change = state.get("proposed_action")
        approval = state.get("approval")
        if not change:
            result = {"status": "REFUSED", "reason": "No change request to execute."}
        else:
            key = change_hash(change)
            done_before = any(
                h.get("stage") == "EXECUTED" and h.get("idempotency_key") == key
                for h in state.get("action_history", [])
            )
            if done_before:
                result = {"status": "REFUSED", "reason": "Duplicate: this change was already executed.",
                          "idempotency_key": key}
            else:
                result = apply_simulated_change(Path(state["simulator_path"]), change, approval)

        emit("execution", status=result["status"], detail=result.get("record") or result.get("reason"))
        history = {"stage": result["status"], "idempotency_key": result.get("idempotency_key"),
                   "reason": result.get("reason")}
        return {"execution_result": result, "action_history": [history]}

    return executor
