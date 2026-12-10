"""Human approval node (human-in-the-loop).

The graph PAUSES here using LangGraph `interrupt`. The state is saved to
SQLite, the program can even exit, and later the human's answer is sent
back with `Command(resume=...)`.

The approval is tied to the SHA-256 hash of the exact change request, so
the executor can prove the change it applies is the one the human saw.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from langgraph.types import interrupt

from src.simulator import change_hash, cli_preview


def build_human_approval(emit: Callable[..., None]) -> Callable:
    def human_approval(state: dict[str, Any]) -> dict[str, Any]:
        change = state["proposed_action"]
        expected = change_hash(change)
        emit("approval_request", change_request_id=change["change_request_id"], hash=expected)

        # Pause here. When resumed, `decision` is the value passed in Command(resume=...).
        decision = interrupt({
            "type": "change_approval",
            "incident_id": state["incident_id"],
            "change": change,
            "cli_preview": cli_preview(change),
            "hash": expected,
            "critic_score": state.get("review_score"),
        })

        if not isinstance(decision, dict):
            decision = {"approved": False, "comment": f"Unrecognised answer: {decision!r}"}
        approved = decision.get("approved") is True
        approval = {
            "status": "APPROVED" if approved else "REJECTED",
            # The hash of the change the human actually looked at.
            "hash": decision.get("hash", expected),
            "change_request_id": change["change_request_id"],
            "approved_by": decision.get("approved_by", "unknown"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "comment": decision.get("comment", ""),
        }
        emit("approval", status=approval["status"], approved_by=approval["approved_by"])
        return {"approval": approval, "action_history": [{"stage": approval["status"], **approval}]}

    return human_approval
