"""Structured outputs of the three agents (Pydantic models).

Forcing the LLM to fill in a form (instead of writing free text) lets the
code check every field. Analogy: a restaurant order slip with fixed boxes,
so the kitchen never has to guess what the waiter meant.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EvidenceItem(BaseModel):
    tool_call_id: str = Field(description="The exact tool_call_id of the observation this finding comes from.")
    finding: str = Field(description="What that tool output shows, stated factually.")


class RootCause(BaseModel):
    description: str
    confidence: Literal["low", "medium", "high"]
    evidence_ids: list[str] = Field(description="tool_call_ids that support this root cause.")


class ResearchReport(BaseModel):
    """Arguments of the Researcher's `submit_report` tool."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(description="Two or three sentences on what was found.")
    probable_root_causes: list[RootCause]
    evidence: list[EvidenceItem] = Field(description="Every finding, each citing a real tool_call_id.")
    proposed_change_request_id: str | None = Field(
        default=None,
        description="change_request_id returned by create_change_request, or null if no change is proposed.",
    )
    proposed_corrective_action: str = Field(description="Plain-language description of the proposed fix.")
    verification_steps: list[str] = Field(description="How to prove the fix worked after it is applied.")
    response_to_feedback: str = Field(
        default="", description="If the Critic gave feedback, explain how this report addresses it."
    )


class UpdatePlan(BaseModel):
    """Arguments of the Researcher's `update_plan` tool."""

    model_config = ConfigDict(extra="forbid")

    steps: list[str] = Field(min_length=1, max_length=12, description="Ordered investigation steps.")
    rationale: str = Field(description="Why this plan (or why it changed).")


class CriticReview(BaseModel):
    """Structured output of the Critic agent."""

    score: int = Field(description="0-100 quality score.")
    approved: bool = Field(description="Your recommendation. Code makes the final decision.")
    missing_evidence: list[str] = Field(description="Evidence that should be collected but is missing.")
    critical_issues: list[str] = Field(
        description="Blocking problems: wrong facts, unsupported claims, invented settings, unsafe change."
    )
    feedback: str = Field(description="Specific, actionable advice for the Researcher.")


class SummaryDraft(BaseModel):
    """Structured output of the Summarizer agent (the code adds status and the action table)."""

    incident_summary: str
    key_evidence: list[str] = Field(description="Short evidence bullets, each ending with (tool_call_id).")
    root_cause: str
    corrective_action: str
    verification_results: str
    next_steps: list[str]
