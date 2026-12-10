"""Agent 2: the Critic (technical reviewer).

The LLM gives a score and its opinion. Then CODE:
- adds problems found by the automated guardrail checks,
- makes the final decision: approved only if score >= threshold AND no critical issues,
- overrides the LLM's own "approved" value if it disagrees.

Usable on its own:  build_critic(llm, settings).invoke(state)
"""

from __future__ import annotations

import json
from typing import Any, Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable, RunnableLambda

from src import guardrails
from src.agents.prompts import CRITIC_SYSTEM_PROMPT
from src.config import Settings
from src.schemas import CriticReview
from src.state import new_counts

Emit = Callable[..., None]


def automated_checks(report: dict[str, Any], tool_results: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Checks done by code. Their findings are always treated as facts."""
    missing = guardrails.missing_checklist_categories(report, tool_results)
    critical = guardrails.citation_issues(report, tool_results)
    critical += guardrails.change_request_issues(report, tool_results)
    if missing:
        critical.append(f"Evidence checklist incomplete; no cited evidence for: {', '.join(missing)}.")
    return {
        "missing_evidence": [f"Cited {m} evidence" for m in missing],
        "critical_issues": critical,
    }


def _case_file(state: dict[str, Any], checks: dict[str, list[str]]) -> str:
    observations = [
        {"tool_call_id": r["id"], "tool": r["tool"], "args": r["args"], "status": r["status"],
         "output": r.get("output", r.get("error"))}
        for r in state.get("tool_results", [])
    ]
    return json.dumps(
        {
            "incident": {"id": state["incident_id"], "description": state["description"]},
            "report": state["current_report"],
            "change_request": state.get("proposed_action"),
            "tool_observations": observations,
            "automated_checks": checks,
        },
        indent=1,
        default=str,
    )


def build_critic(llm: Any, settings: Settings, emit: Emit | None = None) -> Runnable:
    emit = emit or (lambda *a, **k: None)
    reviewer = llm.with_structured_output(CriticReview)

    def run(state: dict[str, Any]) -> dict[str, Any]:
        report = state.get("current_report") or {}
        attempt = state.get("attempt_count", 1)
        checks = automated_checks(report, state.get("tool_results", []))

        try:
            review: CriticReview = reviewer.invoke(
                [SystemMessage(CRITIC_SYSTEM_PROMPT), HumanMessage(_case_file(state, checks))]
            )
        except Exception as exc:  # the LLM failed: reject safely instead of crashing
            review = CriticReview(score=0, approved=False, missing_evidence=[],
                                  critical_issues=[f"Critic could not complete the review: {type(exc).__name__}"],
                                  feedback="Review failed; please resubmit.")

        score = max(0, min(100, int(review.score)))
        missing = list(dict.fromkeys(checks["missing_evidence"] + review.missing_evidence))
        critical = list(dict.fromkeys(checks["critical_issues"] + review.critical_issues))
        approved = guardrails.final_decision(score, critical, settings.approval_threshold)

        override = ""
        if review.approved != approved:
            override = (f"Code override: the model said approved={review.approved}, but the rule "
                        f"(score >= {settings.approval_threshold} and no critical issues) gives approved={approved}.")

        emit("critic", attempt=attempt, score=score, threshold=settings.approval_threshold, approved=approved,
             missing_evidence=missing, critical_issues=critical, feedback=review.feedback, override=override)

        update: dict[str, Any] = {
            "review_score": score,
            "review_feedback": review.feedback,
            "missing_evidence": missing,
            "critical_issues": critical,
            "review_approved": approved,
            "review_history": [{"attempt": attempt, "score": score, "approved": approved,
                                "model_said_approved": review.approved, "missing_evidence": missing,
                                "critical_issues": critical, "feedback": review.feedback}],
        }
        if approved:
            update["action_history"] = [{"stage": "REVIEW_APPROVED", "attempt": attempt, "score": score}]
            return update

        update["action_history"] = [{"stage": "REVIEW_REJECTED", "attempt": attempt, "score": score}]
        if attempt < settings.max_research_attempts:
            # Send the feedback back to the Researcher and start a fresh attempt budget.
            feedback_message = (
                f"The Critic REJECTED your report (attempt {attempt}, score {score}).\n"
                f"Critical issues:\n" + "\n".join(f"- {c}" for c in critical) +
                "\nMissing evidence:\n" + "\n".join(f"- {m}" for m in missing) +
                f"\nFeedback: {review.feedback}\n\n"
                f"Start attempt {attempt + 1}: collect the missing evidence, then resubmit."
            )
            update.update(
                messages=[HumanMessage(feedback_message)],
                attempt_count=attempt + 1,
                tool_call_counts={**new_counts(), "total": (state.get("tool_call_counts") or {}).get("total", 0)},
                research_phase="research",
                proposed_action=None,
            )
        else:
            update["research_phase"] = "escalate"
        return update

    return RunnableLambda(run, name="critic")
