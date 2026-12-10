"""Agent 3: the Summarizer (incident reporting specialist).

The status (RESOLVED (SIMULATED) / PENDING / ESCALATED) and the action
lifecycle table are produced by CODE from the facts in the state.
The LLM only writes the readable narrative, and if that narrative claims
the incident is resolved when it is not, it is thrown away and replaced
by a plain fact-based summary.

Usable on its own:  build_summarizer(llm, settings).invoke(state)
"""

from __future__ import annotations

import json
from typing import Any, Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable, RunnableLambda

from src import guardrails
from src.agents.prompts import SUMMARIZER_SYSTEM_PROMPT
from src.config import Settings
from src.schemas import SummaryDraft
from src.simulator import cli_preview

Emit = Callable[..., None]


def lifecycle_rows(state: dict[str, Any]) -> list[tuple[str, str]]:
    proposal = state.get("proposed_action")
    approval = state.get("approval") or {}
    execution = state.get("execution_result") or {}
    verification = state.get("verification_result") or {}
    if proposal:
        proposed = (f"YES - {proposal['change_request_id']} on {proposal['device']}: "
                    f"`{'; '.join(s.strip() for s in cli_preview(proposal))}`")
    else:
        proposed = "NO - no change request"
    if approval:
        approved = (f"{approval['status']} by {approval.get('approved_by')} at {approval.get('timestamp')} "
                    f"(hash {str(approval.get('hash'))[:12]}...)")
    else:
        approved = "NOT REQUESTED"
    if execution:
        executed = execution["status"] + (f" - {execution.get('reason')}" if execution.get("reason") else "")
        executed += " (simulator only)" if execution["status"] == "EXECUTED" else ""
    else:
        executed = "NOT EXECUTED"
    if verification:
        verified = "PASSED" if verification.get("success") else "FAILED"
        failed = [c["name"] for c in verification.get("checks", []) if not c["passed"]]
        verified += f" - failed checks: {', '.join(failed)}" if failed else " - all checks passed"
    else:
        verified = "NOT RUN"
    return [("PROPOSED", proposed), ("APPROVED", approved), ("EXECUTED", executed), ("VERIFIED", verified)]


def fact_based_draft(state: dict[str, Any], status: str, reason: str) -> SummaryDraft:
    """A summary built only from state facts (used when the LLM output can't be trusted)."""
    report = state.get("current_report") or {}
    causes = "; ".join(c["description"] for c in report.get("probable_root_causes", [])) or "Not determined."
    return SummaryDraft(
        incident_summary=f"{state['incident_id']}: {state['description']}",
        key_evidence=[f"{e['finding']} ({e['tool_call_id']})" for e in report.get("evidence", [])],
        root_cause=causes,
        corrective_action=report.get("proposed_corrective_action", "None."),
        verification_results=reason,
        next_steps=["Review the evidence and escalate to a senior engineer."] if status != guardrails.RESOLVED else [],
    )


def render_markdown(state: dict[str, Any], draft: SummaryDraft, status: str, reason: str) -> str:
    lines = [
        f"# Incident Report: {state['incident_id']}",
        "",
        f"**Final status:** {status}",
        f"**Status reason:** {reason}",
        "",
        "> Simulated training exercise. All changes were applied only to a local JSON simulator.",
        "",
        "## Incident summary",
        draft.incident_summary,
        "",
        "## Key evidence",
        *[f"- {item}" for item in draft.key_evidence],
        "",
        "## Root cause",
        draft.root_cause,
        "",
        "## Corrective action",
        draft.corrective_action,
        "",
        "## Action lifecycle",
        "| Stage | Result |",
        "|---|---|",
        *[f"| {stage} | {value} |" for stage, value in lifecycle_rows(state)],
        "",
        "## Verification results",
        draft.verification_results,
    ]
    if draft.next_steps:
        lines += ["", "## Next steps", *[f"- {s}" for s in draft.next_steps]]
    history = state.get("review_history", [])
    if history:
        lines += ["", "## Review history", "| Attempt | Score | Decision |", "|---|---|---|"]
        lines += [f"| {h['attempt']} | {h['score']} | {'APPROVED' if h['approved'] else 'REJECTED'} |" for h in history]
    return "\n".join(lines) + "\n"


def build_summarizer(llm: Any, settings: Settings, emit: Emit | None = None) -> Runnable:
    emit = emit or (lambda *a, **k: None)
    writer = llm.with_structured_output(SummaryDraft)

    def run(state: dict[str, Any]) -> dict[str, Any]:
        status, reason = guardrails.determine_final_status(state)
        case_file = json.dumps(
            {
                "incident": {"id": state["incident_id"], "description": state["description"]},
                "final_status_decided_by_code": status,
                "status_reason": reason,
                "researcher_report": state.get("current_report"),
                "critic_reviews": state.get("review_history", []),
                "action_lifecycle": dict(lifecycle_rows(state)),
                "execution_result": state.get("execution_result"),
                "verification_result": state.get("verification_result"),
            },
            indent=1,
            default=str,
        )
        try:
            draft: SummaryDraft = writer.invoke([SystemMessage(SUMMARIZER_SYSTEM_PROMPT), HumanMessage(case_file)])
        except Exception as exc:
            emit("warning", message=f"Summarizer LLM failed ({type(exc).__name__}); using fact-based summary.")
            draft = fact_based_draft(state, status, reason)

        if status != guardrails.RESOLVED and guardrails.summary_claims_resolution(draft.model_dump_json()):
            emit("warning", message="Summarizer claimed resolution that the facts do not support; replaced.")
            draft = fact_based_draft(state, status, reason)

        markdown = render_markdown(state, draft, status, reason)
        emit("final_report", final_status=status, markdown=markdown)
        return {"final_status": status, "final_report": markdown,
                "action_history": [{"stage": "REPORTED", "final_status": status}]}

    return RunnableLambda(run, name="summarizer")
