"""The tool registry: one place that lists every tool, its argument schema,
its description, which evidence category it provides, and which agent may use it.

Analogy: the school office's key cabinet. Each key (tool) has a label,
and a list says which staff member may take which key.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ValidationError

from src.schemas import ResearchReport, UpdatePlan
from src.tools import implementations as impl
from src.tools import schemas


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_schema: type[BaseModel]
    func: Callable[..., dict] | None  # None for "control" tools handled by the graph
    category: str | None  # evidence checklist category this tool provides
    counts_against_budget: bool


TOOL_SPECS: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in [
        ToolSpec(
            "get_device_inventory",
            "List network devices (type, model, management IP, reachability), endpoints "
            "(name, IP, VLAN, switch port) and physical links.",
            schemas.GetDeviceInventoryArgs,
            impl.get_device_inventory,
            "inventory",
            True,
        ),
        ToolSpec(
            "get_vlan_trunk_diagnostics",
            "On a switch: show the VLAN database, access ports per VLAN, and trunk ports with "
            "status, native VLAN, VLANs allowed on the trunk, and VLANs allowed and active.",
            schemas.GetVlanTrunkDiagnosticsArgs,
            impl.get_vlan_trunk_diagnostics,
            "vlan_trunk",
            True,
        ),
        ToolSpec(
            "get_router_interface_diagnostics",
            "On a router: show interfaces and subinterfaces (status, protocol, 802.1Q encapsulation, "
            "IP address) and the connected routes in the routing table.",
            schemas.GetRouterInterfaceDiagnosticsArgs,
            impl.get_router_interface_diagnostics,
            "router",
            True,
        ),
        ToolSpec(
            "test_connectivity",
            "Simulated ping from an endpoint to another endpoint or to an IP address in the network. "
            "Computed from the current network state.",
            schemas.TestConnectivityArgs,
            impl.test_connectivity,
            "connectivity",
            True,
        ),
        ToolSpec(
            "retrieve_knowledge",
            "Search the local troubleshooting documentation. Returns snippets with their source file names.",
            schemas.RetrieveKnowledgeArgs,
            impl.retrieve_knowledge,
            "knowledge",
            True,
        ),
        ToolSpec(
            "create_change_request",
            "Create a structured change PROPOSAL (it does not change anything). A human must approve it "
            "before anything is applied, and only in the simulator.",
            schemas.CreateChangeRequestArgs,
            impl.create_change_request,
            "change_request",
            True,
        ),
        ToolSpec(
            "update_plan",
            "Record or revise your investigation plan. Call it first, and again whenever observations "
            "change your plan. Does not use the tool budget.",
            UpdatePlan,
            None,
            None,
            False,
        ),
        ToolSpec(
            "submit_report",
            "Submit your structured investigation report to the Critic. Call it alone, after you have "
            "read all observations.",
            ResearchReport,
            None,
            None,
            False,
        ),
    ]
}

# Which agent may use which tool. The Critic and Summarizer use no tools.
# apply_simulated_change is deliberately NOT in this registry at all.
AGENT_TOOL_ALLOWLIST: dict[str, frozenset[str]] = {
    "researcher": frozenset(TOOL_SPECS),
    "critic": frozenset(),
    "summarizer": frozenset(),
}

# The evidence categories the Critic checklist requires in every report.
REQUIRED_EVIDENCE_CATEGORIES = ("inventory", "vlan_trunk", "router", "connectivity", "knowledge")


def is_allowed(agent: str, tool_name: str) -> bool:
    return tool_name in AGENT_TOOL_ALLOWLIST.get(agent, frozenset())


def _never_called_directly(**_: Any) -> str:
    raise RuntimeError("Tools are executed by the tool executor node, not by LangChain.")


def langchain_tools(agent: str, only: list[str] | None = None) -> list[StructuredTool]:
    """Tool definitions (name, description, JSON schema) to bind to the agent's LLM."""
    names = only or sorted(AGENT_TOOL_ALLOWLIST[agent])
    tools = []
    for name in names:
        if not is_allowed(agent, name):
            raise PermissionError(f"Agent '{agent}' may not use tool '{name}'.")
        spec = TOOL_SPECS[name]
        tools.append(
            StructuredTool.from_function(
                func=_never_called_directly,
                name=spec.name,
                description=spec.description,
                args_schema=spec.args_schema,
            )
        )
    return tools


def execute_tool(name: str, raw_args: dict[str, Any], ctx: impl.ToolContext) -> dict[str, Any]:
    """Validate the arguments and run one network tool. Never raises; returns a status dict."""
    spec = TOOL_SPECS.get(name)
    if spec is None or spec.func is None:
        return {"status": "error", "error": f"'{name}' is not an executable network tool."}
    sim = ctx.simulator()
    try:
        args = spec.args_schema.model_validate(
            raw_args or {}, context={"sim": sim, "known_tool_call_ids": ctx.known_tool_call_ids}
        )
    except ValidationError as exc:
        problems = "; ".join(err["msg"] for err in exc.errors())
        return {"status": "invalid_arguments", "error": f"Argument validation failed: {problems}"}
    try:
        return {"status": "ok", "output": spec.func(args, ctx, sim)}
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}


def to_observation_text(tool_call_id: str, result: dict[str, Any]) -> str:
    """Text the LLM sees as the tool's answer. Starts with the evidence id to cite."""
    body = result.get("output") if result.get("status") == "ok" else {"error": result.get("error")}
    return json.dumps(
        {"evidence_id": tool_call_id, "status": result.get("status"), "result": body}, indent=1
    )
