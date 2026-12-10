"""Agent 1: the Researcher (network investigator).

One call of this Runnable = one "think" step of the Researcher:
it reads the conversation so far and either
  - asks for tools (the tool executor node will run them), or
  - submits a structured report (goes to the Critic).

It is a LangChain Runnable, so it can be used on its own:
    researcher = build_researcher(llm, settings)
    update = researcher.invoke(state)
"""

from __future__ import annotations

from typing import Any, Callable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import ValidationError

from src import guardrails
from src.agents.prompts import (
    BUDGET_EXHAUSTED_NOTICE,
    NO_TOOL_NUDGE,
    RESEARCHER_SYSTEM_PROMPT,
    incident_brief,
)
from src.config import Settings
from src.schemas import ResearchReport
from src.state import new_counts
from src.tools.registry import langchain_tools

Emit = Callable[..., None]


def message_text(message: Any) -> str:
    """Plain text of a message (content can be a string or a list of blocks)."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    parts = [b.get("text", "") if isinstance(b, dict) else str(b) for b in content]
    return "".join(parts)


def _fallback_report(attempt: int) -> dict[str, Any]:
    """Used only if the LLM repeatedly fails to submit a valid report (bounded retries)."""
    return ResearchReport(
        summary=f"The Researcher did not produce a valid report in attempt {attempt}.",
        probable_root_causes=[],
        evidence=[],
        proposed_change_request_id=None,
        proposed_corrective_action="None (no valid report).",
        verification_steps=[],
    ).model_dump()


def build_researcher(llm: Any, settings: Settings, emit: Emit | None = None) -> Runnable:
    emit = emit or (lambda *a, **k: None)
    all_tools = langchain_tools("researcher")
    report_only = langchain_tools("researcher", only=["submit_report"])

    def run(state: dict[str, Any]) -> dict[str, Any]:
        attempt = state.get("attempt_count", 1)
        counts = dict(state.get("tool_call_counts") or new_counts())
        new_messages: list[Any] = []

        if not state.get("messages"):
            new_messages.append(HumanMessage(incident_brief(state["incident_id"], state["description"])))
        if counts["turns"] == 0:
            emit("attempt_start", attempt=attempt, budget=settings.tool_budget_for_attempt(attempt))

        # Safety valve: an LLM that keeps failing gets a code-made (empty) report, which the Critic rejects.
        if counts["turns"] >= settings.max_researcher_turns_per_attempt + 2:
            report = _fallback_report(attempt)
            emit("warning", message="Researcher turn limit reached; submitting an empty fallback report.")
            emit("report", attempt=attempt, report=report)
            counts["turns"] += 1
            return {
                "messages": new_messages,
                "current_report": report,
                "evidence": [],
                "proposed_action": None,
                "research_phase": "review",
                "tool_call_counts": counts,
            }

        remaining = guardrails.budget_remaining(settings, attempt, counts)
        forced = remaining <= 0 or counts["turns"] >= settings.max_researcher_turns_per_attempt
        if forced:
            reason = "tool budget used up" if remaining <= 0 else "turn limit reached"
            emit("budget_exhausted", reason=reason)
            new_messages.append(HumanMessage(BUDGET_EXHAUSTED_NOTICE))
            model = llm.bind_tools(report_only, tool_choice="submit_report")
        else:
            model = llm.bind_tools(all_tools)

        prompt = [SystemMessage(RESEARCHER_SYSTEM_PROMPT), *state.get("messages", []), *new_messages]
        ai: AIMessage = model.invoke(prompt)
        new_messages.append(ai)
        counts["turns"] += 1

        text = message_text(ai).strip()
        if text:
            emit("assistant_note", text=text)

        update: dict[str, Any] = {"messages": new_messages, "tool_call_counts": counts}
        calls = ai.tool_calls or []

        if len(calls) == 1 and calls[0]["name"] == "submit_report" and not ai.invalid_tool_calls:
            call = calls[0]
            try:
                report = ResearchReport.model_validate(call["args"]).model_dump()
            except ValidationError as exc:
                problems = "; ".join(e["msg"] for e in exc.errors())
                new_messages.append(ToolMessage(f"Report rejected by schema check: {problems}", tool_call_id=call["id"]))
                update["research_phase"] = "research"
                return update
            new_messages.append(ToolMessage("Report received. Sent to the Critic for review.", tool_call_id=call["id"]))
            proposal = guardrails.find_change_request(report, state.get("tool_results", []))
            emit("report", attempt=attempt, report=report)
            update.update(
                current_report=report,
                evidence=report["evidence"],
                proposed_action=proposal,
                research_phase="review",
            )
        elif calls or ai.invalid_tool_calls:
            update["research_phase"] = "tools"
        else:
            new_messages.append(HumanMessage(NO_TOOL_NUDGE))
            update["research_phase"] = "research"
        return update

    return RunnableLambda(run, name="researcher")
