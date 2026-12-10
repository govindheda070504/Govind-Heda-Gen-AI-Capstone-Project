"""Router functions for the graph's conditional edges (plain Python).

Analogy: the signpost at a crossroads. It reads the case folder and
points to the next desk. It never changes the folder.
"""

from __future__ import annotations

from typing import Any


def after_researcher(state: dict[str, Any]) -> str:
    phase = state.get("research_phase")
    if phase == "tools":
        return "tool_executor"
    if phase == "review":
        return "critic"
    return "researcher"


def after_critic(state: dict[str, Any]) -> str:
    if state.get("review_approved"):
        return "human_approval" if state.get("proposed_action") else "summarizer"
    if state.get("research_phase") == "escalate":
        return "escalate"
    return "researcher"


def after_approval(state: dict[str, Any]) -> str:
    approval = state.get("approval") or {}
    return "executor" if approval.get("status") == "APPROVED" else "summarizer"


def after_executor(state: dict[str, Any]) -> str:
    result = state.get("execution_result") or {}
    return "verifier" if result.get("status") == "EXECUTED" else "summarizer"
