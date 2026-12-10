"""The shared state that every node in the graph reads and updates.

Analogy: the case folder that travels from desk to desk in an office.
Each desk (node) reads the folder and adds its own pages.

A "reducer" says HOW a new value is combined with the old one:
- `add_messages` / `operator.add`: append to the list (keep history).
- no reducer: the new value replaces the old one.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Optional, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class IncidentState(TypedDict, total=False):
    # Incident intake
    incident_id: str
    description: str
    scenario_file: str
    simulator_path: str

    # Researcher conversation and observations
    messages: Annotated[list[AnyMessage], add_messages]
    tool_results: Annotated[list[dict[str, Any]], operator.add]
    plan: list[str]
    evidence: list[dict[str, Any]]
    current_report: Optional[dict[str, Any]]
    research_phase: str  # "research" | "tools" | "review"

    # Critic review
    review_score: int
    review_feedback: str
    missing_evidence: list[str]
    critical_issues: list[str]
    review_approved: bool  # decided by code, not the LLM
    review_history: Annotated[list[dict[str, Any]], operator.add]

    # Loop control and budgets
    attempt_count: int
    tool_call_counts: dict[str, int]  # {"attempt": n, "total": n, "turns": n}
    escalated: bool
    escalation_reason: str

    # Change lifecycle
    proposed_action: Optional[dict[str, Any]]
    approval: Optional[dict[str, Any]]  # {status, hash, approved_by, timestamp, comment}
    execution_result: Optional[dict[str, Any]]
    verification_result: Optional[dict[str, Any]]
    action_history: Annotated[list[dict[str, Any]], operator.add]

    # Outcome
    final_status: str  # RESOLVED (SIMULATED) | PENDING | ESCALATED
    final_report: str


def new_counts() -> dict[str, int]:
    return {"attempt": 0, "total": 0, "turns": 0}
