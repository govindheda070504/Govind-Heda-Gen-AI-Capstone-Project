"""A scripted fake LLM so tests run offline, with no API key.

It offers the same two methods the agents use on a real ChatOpenAI model:
`bind_tools(...)` and `with_structured_output(...)`.

The fake Researcher is not a fixed script: it reads the observations in the
conversation and decides the next tool from what it sees (device names come
from the inventory, the fix comes from the diagnostics).
"""

from __future__ import annotations

import itertools
import json
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.schemas import CriticReview, SummaryDraft


def _observations(messages: list) -> list[dict[str, Any]]:
    """Pair each ToolMessage with the tool call that produced it."""
    calls = {}
    for m in messages:
        if isinstance(m, AIMessage):
            for c in m.tool_calls:
                calls[c["id"]] = c
    out = []
    for m in messages:
        if isinstance(m, ToolMessage) and m.tool_call_id in calls:
            try:
                body = json.loads(m.content)
            except (TypeError, json.JSONDecodeError):
                continue
            out.append({"id": m.tool_call_id, "tool": calls[m.tool_call_id]["name"],
                        "args": calls[m.tool_call_id]["args"], "status": body["status"], "result": body["result"]})
    return out


class FakeInvestigator:
    """Decides the next tool call(s) from the observations so far."""

    def __init__(self, llm: "ScriptedLLM"):
        self.llm = llm

    def _call(self, name: str, **args) -> dict:
        return {"name": name, "args": args, "id": f"call_{next(self.llm.ids)}", "type": "tool_call"}

    def __call__(self, messages: list, tool_names: list[str], tool_choice: Any) -> AIMessage:
        obs = _observations(messages)
        ok = [o for o in obs if o["status"] == "ok"]
        have = lambda tool: [o for o in ok if o["tool"] == tool]  # noqa: E731
        tried = lambda tool: [o for o in obs if o["tool"] == tool]  # noqa: E731

        if tool_choice == "submit_report" or tool_names == ["submit_report"]:
            return AIMessage(content="", tool_calls=[self._call("submit_report", **self.report(ok))])

        if not tried("update_plan"):
            plan = ["Get the inventory", "Test connectivity", "Check router", "Check switch", "Read docs", "Propose fix"]
            return AIMessage(content="Starting investigation.", tool_calls=[
                self._call("update_plan", steps=plan, rationale="Work from the symptom outward."),
                self._call("get_device_inventory"),
            ])
        if not have("get_device_inventory"):
            return AIMessage(content="", tool_calls=[self._call("get_device_inventory")])
        inventory = have("get_device_inventory")[0]["result"]
        switches = [d["name"] for d in inventory["devices"] if d["type"] == "switch"]
        routers = [d["name"] for d in inventory["devices"] if d["type"] == "router"]
        by_vlan: dict[int, list[str]] = {}
        for ep in inventory["endpoints"]:
            by_vlan.setdefault(ep["vlan"], []).append(ep["name"])
        vlans = sorted(by_vlan)

        if not have("test_connectivity"):
            a, b = by_vlan[vlans[0]][0], by_vlan[vlans[1]][0]
            return AIMessage(content="", tool_calls=[
                self._call("test_connectivity", source=a, destination=b),
                self._call("test_connectivity", source=a, destination=by_vlan[vlans[0]][1]),
            ])
        if not have("get_router_interface_diagnostics"):
            return AIMessage(content="", tool_calls=[self._call("get_router_interface_diagnostics", device=routers[0])])

        router = have("get_router_interface_diagnostics")[0]["result"]
        down = [i for i in router["interfaces"] if i["encapsulation"] and i["status"] != "up"]
        if down:
            # Router-side problem found: read docs first, then confirm the switch side.
            if not have("retrieve_knowledge"):
                return AIMessage(content="", tool_calls=[
                    self._call("retrieve_knowledge", query="router subinterface administratively down no shutdown")])
            if not have("get_vlan_trunk_diagnostics"):
                return AIMessage(content="", tool_calls=[self._call("get_vlan_trunk_diagnostics", device=switches[0])])
            change = dict(device=routers[0], interface=down[0]["interface"], action="no_shutdown_interface",
                          vlan=None, preserve_existing=True)
        else:
            if not have("get_vlan_trunk_diagnostics"):
                return AIMessage(content="", tool_calls=[self._call("get_vlan_trunk_diagnostics", device=switches[0])])
            diag = have("get_vlan_trunk_diagnostics")[0]["result"]
            used = {p["vlan"] for p in diag["access_ports"]}
            trunk = diag["trunks"][0]
            missing = sorted(used - set(trunk["vlans_allowed_on_trunk"]))
            if not have("retrieve_knowledge"):
                return AIMessage(content="", tool_calls=[
                    self._call("retrieve_knowledge", query="trunk allowed vlan missing add")])
            change = dict(device=switches[0], interface=trunk["interface"], action="add_trunk_allowed_vlan",
                          vlan=missing[0] if missing else None, preserve_existing=True)

        if not have("create_change_request"):
            evidence = [o["id"] for o in ok if o["tool"] != "update_plan"]
            return AIMessage(content="", tool_calls=[self._call(
                "create_change_request", reason="Restore the broken part of the inter-VLAN path.",
                evidence_ids=evidence, **change)])
        return AIMessage(content="Done.", tool_calls=[self._call("submit_report", **self.report(ok))])

    @staticmethod
    def report(ok: list[dict]) -> dict:
        evidence = [{"tool_call_id": o["id"], "finding": f"{o['tool']} output observed"}
                    for o in ok if o["tool"] not in ("update_plan", "create_change_request")]
        crs = [o for o in ok if o["tool"] == "create_change_request"]
        cr_id = crs[-1]["result"]["proposal"]["change_request_id"] if crs else None
        return {
            "summary": "Scripted investigation summary.",
            "probable_root_causes": [{"description": "Inter-VLAN path broken", "confidence": "high",
                                      "evidence_ids": [e["tool_call_id"] for e in evidence[:1]]}],
            "evidence": evidence,
            "proposed_change_request_id": cr_id,
            "proposed_corrective_action": "Apply the change request." if cr_id else "Not yet determined.",
            "verification_steps": ["Re-run diagnostics", "Ping across VLANs"],
        }


class FixedOrderResearcher:
    """Calls a given list of (tool, args) in order, then submits. Used to show the
    executor does not assume any fixed tool order."""

    def __init__(self, llm: "ScriptedLLM", steps: list[tuple[str, dict]]):
        self.llm, self.steps = llm, list(steps)

    def __call__(self, messages, tool_names, tool_choice):
        done = len([m for m in messages if isinstance(m, ToolMessage)])
        if tool_choice == "submit_report" or done >= len(self.steps):
            ok = [o for o in _observations(messages) if o["status"] == "ok"]
            return AIMessage(content="", tool_calls=[{"name": "submit_report", "args": FakeInvestigator.report(ok),
                                                      "id": f"call_{next(self.llm.ids)}", "type": "tool_call"}])
        name, args = self.steps[done]
        return AIMessage(content="", tool_calls=[{"name": name, "args": args,
                                                  "id": f"call_{next(self.llm.ids)}", "type": "tool_call"}])


class ScriptedLLM:
    def __init__(self, researcher=None, critic_score: int | None = None, critic_says_approved: bool | None = None,
                 summary_claims_resolved: bool = False):
        self.ids = itertools.count(1)
        self.researcher = researcher or FakeInvestigator(self)
        self.critic_score = critic_score
        self.critic_says_approved = critic_says_approved
        self.summary_claims_resolved = summary_claims_resolved
        self.prompts: list[list] = []
        self.tool_sequence: list[str] = []
        self.bindings: list[tuple[list[str], Any]] = []

    # --- same interface as ChatOpenAI ---
    def bind_tools(self, tools, tool_choice=None, **kwargs):
        names = [t.name for t in tools]
        self.bindings.append((names, tool_choice))
        return _Bound(self, names, tool_choice)

    def with_structured_output(self, schema, **kwargs):
        return _Structured(self, schema)

    # --- fake critic / summarizer ---
    def critic(self, messages) -> CriticReview:
        case = json.loads(messages[-1].content)
        automated_ok = not case["automated_checks"]["critical_issues"]
        score = self.critic_score if self.critic_score is not None else (92 if automated_ok else 60)
        approved = self.critic_says_approved if self.critic_says_approved is not None else score >= 85
        return CriticReview(score=score, approved=approved, missing_evidence=[], critical_issues=[],
                            feedback="Looks grounded." if automated_ok else "Collect the missing evidence.")

    def summarizer(self, messages) -> SummaryDraft:
        case = json.loads(messages[-1].content)
        verification = "Incident is RESOLVED." if self.summary_claims_resolved else case["status_reason"]
        return SummaryDraft(incident_summary=f"Incident {case['incident']['id']}", key_evidence=["see report (call_1)"],
                            root_cause="From the researcher report.", corrective_action="See lifecycle.",
                            verification_results=verification, next_steps=[])


class _Bound:
    def __init__(self, llm: ScriptedLLM, names: list[str], tool_choice: Any):
        self.llm, self.names, self.tool_choice = llm, names, tool_choice

    def invoke(self, messages, *args, **kwargs) -> AIMessage:
        self.llm.prompts.append(list(messages))
        ai = self.llm.researcher(messages, self.names, self.tool_choice)
        self.llm.tool_sequence.extend(c["name"] for c in ai.tool_calls)
        return ai


class _Structured:
    def __init__(self, llm: ScriptedLLM, schema):
        self.llm, self.schema = llm, schema

    def invoke(self, messages, *args, **kwargs):
        self.llm.prompts.append(list(messages))
        if self.schema is CriticReview:
            return self.llm.critic(messages)
        if self.schema is SummaryDraft:
            return self.llm.summarizer(messages)
        raise AssertionError(f"unexpected schema {self.schema}")


def human(approved: bool, payload_hash: str, who: str = "pytest") -> dict:
    return {"approved": approved, "approved_by": who, "hash": payload_hash, "comment": "test"}


__all__ = ["ScriptedLLM", "FakeInvestigator", "FixedOrderResearcher", "human", "HumanMessage"]
