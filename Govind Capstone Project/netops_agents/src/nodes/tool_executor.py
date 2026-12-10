"""Tool executor node (plain Python, not an LLM).

Runs the tools the Researcher asked for, with these checks in code:
1. Allowlist: the tool must be allowed for the Researcher.
2. Budget: per-attempt and total limits on network tool calls.
3. Argument validation: Pydantic schemas reject unknown devices/interfaces/VLANs.
Every call (allowed or not) is recorded in `tool_results` with its tool_call_id.

Analogy: the restaurant kitchen. The waiter (LLM) brings order slips;
the kitchen checks each slip is on the menu and within the table's budget,
then cooks it and sends back the dish (observation).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from langchain_core.messages import AIMessage, ToolMessage
from pydantic import ValidationError

from src import guardrails
from src.config import Settings
from src.schemas import UpdatePlan
from src.state import new_counts
from src.tools.implementations import ToolContext
from src.tools.registry import execute_tool, is_allowed, to_observation_text


def build_tool_executor(settings: Settings, emit: Callable[..., None], agent: str = "researcher") -> Callable:
    def tool_executor(state: dict[str, Any]) -> dict[str, Any]:
        last = state["messages"][-1]
        assert isinstance(last, AIMessage), "tool executor expects the last message to be the model's"
        attempt = state.get("attempt_count", 1)
        counts = dict(state.get("tool_call_counts") or new_counts())
        known_ok = {r["id"] for r in state.get("tool_results", []) if r.get("status") == "ok"}
        change_requests = sum(
            1 for r in state.get("tool_results", [])
            if r["tool"] == "create_change_request" and r["status"] == "ok"
        )
        results: list[dict[str, Any]] = []
        messages: list[ToolMessage] = []
        plan_update: dict[str, Any] = {}

        def record(call_id: str, name: str, args: dict, result: dict[str, Any]) -> None:
            results.append({
                "id": call_id, "tool": name, "args": args, "status": result["status"],
                "output": result.get("output"), "error": result.get("error"),
                "attempt": attempt, "ts": datetime.now(timezone.utc).isoformat(),
            })
            messages.append(ToolMessage(to_observation_text(call_id, result), tool_call_id=call_id, name=name))
            if result["status"] == "blocked":
                emit("blocked", id=call_id, tool=name, reason=result["error"])
            else:
                emit("observation", id=call_id, tool=name, status=result["status"],
                     result=result.get("output") if result["status"] == "ok" else result.get("error"))

        for call in last.tool_calls:
            call_id, name, args = call["id"], call["name"], call.get("args") or {}
            emit("tool_call", id=call_id, tool=name, args=args)

            if not is_allowed(agent, name):
                record(call_id, name, args, {"status": "blocked", "error": f"Tool '{name}' is not allowed for {agent}."})
            elif name == "submit_report":
                record(call_id, name, args, {"status": "error",
                                             "error": "submit_report must be called alone, after reading observations."})
            elif name == "update_plan":
                try:
                    plan = UpdatePlan.model_validate(args)
                    plan_update = {"plan": plan.steps}
                    emit("plan", steps=plan.steps, rationale=plan.rationale)
                    record(call_id, name, args, {"status": "ok", "output": {"recorded": True}})
                except ValidationError as exc:
                    record(call_id, name, args, {"status": "invalid_arguments", "error": str(exc.errors()[0]["msg"])})
            elif guardrails.budget_remaining(settings, attempt, counts) <= 0:
                record(call_id, name, args, {"status": "blocked", "error": "Tool budget exhausted for this attempt."})
            else:
                counts["attempt"] += 1
                counts["total"] += 1
                ctx = ToolContext(
                    incident_id=state["incident_id"],
                    simulator_path=Path(state["simulator_path"]),
                    knowledge_dir=settings.knowledge_dir,
                    known_tool_call_ids=set(known_ok),
                    existing_change_requests=change_requests,
                )
                result = execute_tool(name, args, ctx)
                if result["status"] == "ok":
                    known_ok.add(call_id)
                    if name == "create_change_request":
                        change_requests += 1
                record(call_id, name, args, result)

        # Tool calls whose arguments were not even valid JSON.
        for bad in last.invalid_tool_calls or []:
            call_id = bad.get("id") or f"invalid-{len(results)}"
            record(call_id, bad.get("name") or "unknown", {},
                   {"status": "invalid_arguments", "error": f"Could not parse arguments: {bad.get('error')}"})

        return {"messages": messages, "tool_results": results, "tool_call_counts": counts,
                "research_phase": "research", **plan_update}

    return tool_executor
