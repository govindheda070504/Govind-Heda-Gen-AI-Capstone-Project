"""Safety rules enforced in plain Python code, OUTSIDE the LLM.

An LLM can make mistakes or be confidently wrong, so the important
decisions are re-checked here. Analogy: a school exam where the teacher
(code) checks the student's (LLM's) answers against the textbook (tool
results) instead of trusting the student's own grade.
"""

from __future__ import annotations

import re
from typing import Any

from src.config import Settings
from src.tools.registry import REQUIRED_EVIDENCE_CATEGORIES, TOOL_SPECS


def successful_results(tool_results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """tool_call_id -> result, for tool calls that actually succeeded."""
    return {r["id"]: r for r in tool_results if r.get("status") == "ok"}


def citation_issues(report: dict[str, Any], tool_results: list[dict[str, Any]]) -> list[str]:
    """Every evidence item (and root cause) must cite a real, successful tool_call_id."""
    ok = successful_results(tool_results)
    issues = []
    if not report.get("evidence"):
        issues.append("Report contains no evidence items.")
    for item in report.get("evidence", []):
        if item.get("tool_call_id") not in ok:
            issues.append(
                f"Evidence cites tool_call_id '{item.get('tool_call_id')}' which is not a successful tool result."
            )
    for cause in report.get("probable_root_causes", []):
        for ref in cause.get("evidence_ids", []):
            if ref not in ok:
                issues.append(f"Root cause cites unknown tool_call_id '{ref}'.")
    return issues


def missing_checklist_categories(report: dict[str, Any], tool_results: list[dict[str, Any]]) -> list[str]:
    """Which required evidence categories are not backed by a cited, successful tool result."""
    ok = successful_results(tool_results)
    covered = set()
    for item in report.get("evidence", []):
        result = ok.get(item.get("tool_call_id"))
        if result:
            category = TOOL_SPECS[result["tool"]].category
            if category:
                covered.add(category)
    return [c for c in REQUIRED_EVIDENCE_CATEGORIES if c not in covered]


def find_change_request(report: dict[str, Any], tool_results: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Look up the change proposal the report refers to. It must come from a real tool result,
    so the LLM cannot invent a change that was never validated."""
    ref = report.get("proposed_change_request_id")
    if not ref:
        return None
    for result in tool_results:
        if result.get("tool") != "create_change_request" or result.get("status") != "ok":
            continue
        proposal = result["output"]["proposal"]
        if ref in (proposal["change_request_id"], result["id"]):
            return proposal
    return None


def change_request_issues(report: dict[str, Any], tool_results: list[dict[str, Any]]) -> list[str]:
    ref = report.get("proposed_change_request_id")
    if not ref:
        return ["No change request was created with create_change_request, so there is nothing to approve."]
    if find_change_request(report, tool_results) is None:
        return [f"proposed_change_request_id '{ref}' does not match any successful create_change_request result."]
    return []


def budget_remaining(settings: Settings, attempt: int, counts: dict[str, int]) -> int:
    """Network tool calls still allowed right now (the smaller of the two limits)."""
    per_attempt = settings.tool_budget_for_attempt(attempt) - counts.get("attempt", 0)
    total = settings.max_tool_calls_total - counts.get("total", 0)
    return max(0, min(per_attempt, total))


def final_decision(score: int, critical_issues: list[str], threshold: int) -> bool:
    """The ONLY place an approval decision is made: code, not the LLM."""
    return score >= threshold and not critical_issues


RESOLVED = "RESOLVED (SIMULATED)"
PENDING = "PENDING"
ESCALATED = "ESCALATED"


def determine_final_status(state: dict[str, Any]) -> tuple[str, str]:
    """Decide the incident status from facts in the state. Returns (status, reason).

    RESOLVED only when an approved change was executed AND verification passed.
    """
    if state.get("escalated"):
        return ESCALATED, state.get("escalation_reason", "Escalated.")
    approval = state.get("approval") or {}
    execution = state.get("execution_result") or {}
    verification = state.get("verification_result") or {}
    if not state.get("proposed_action"):
        return PENDING, "No corrective change was proposed."
    if approval.get("status") == "REJECTED":
        return PENDING, "The human rejected the proposed change; nothing was executed."
    if approval.get("status") != "APPROVED":
        return PENDING, "The change was not approved."
    if execution.get("status") != "EXECUTED":
        return PENDING, f"The change was not executed: {execution.get('reason', 'unknown reason')}."
    if verification.get("success") is True:
        return RESOLVED, "Approved change executed in the simulator and verification passed."
    return ESCALATED, "The change was executed but verification FAILED; further investigation is needed."


_STATUS_WORD = re.compile(r"(?<!NOT )\bRESOLVED\b")
_RESOLVED_PHRASE = re.compile(r"(?<!not )\b(is|was|been|successfully|fully|now)\s+resolved\b", re.IGNORECASE)


def summary_claims_resolution(text: str) -> bool:
    """True if the text claims the incident is resolved."""
    return bool(_STATUS_WORD.search(text) or _RESOLVED_PHRASE.search(text))
