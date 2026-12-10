"""Escalation node: the Critic rejected too many attempts. Stop and hand over to a human expert."""

from __future__ import annotations

from typing import Any, Callable


def build_escalation(emit: Callable[..., None]) -> Callable:
    def escalate(state: dict[str, Any]) -> dict[str, Any]:
        reason = (f"The Critic rejected {state.get('attempt_count')} research attempts "
                  f"(last score {state.get('review_score')}). No change will be proposed; "
                  "a senior engineer must take over.")
        emit("escalation", reason=reason)
        return {"escalated": True, "escalation_reason": reason, "proposed_action": None,
                "action_history": [{"stage": "ESCALATED", "reason": reason}]}

    return escalate
