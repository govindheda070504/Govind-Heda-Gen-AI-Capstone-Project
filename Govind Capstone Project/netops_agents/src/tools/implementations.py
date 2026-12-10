"""What each tool actually does. All tools only READ the simulator,
except create_change_request, which only writes a PROPOSAL into the
agent state (it never touches the network file).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.knowledge import KnowledgeBase
from src.simulator import NetworkSimulator, cli_preview


@dataclass
class ToolContext:
    """Everything a tool needs to run, passed in by the tool executor node."""

    incident_id: str
    simulator_path: Path
    knowledge_dir: Path
    known_tool_call_ids: set[str] = field(default_factory=set)
    existing_change_requests: int = 0

    def simulator(self) -> NetworkSimulator:
        return NetworkSimulator(self.simulator_path)


def get_device_inventory(args: Any, ctx: ToolContext, sim: NetworkSimulator) -> dict:
    return sim.inventory()


def get_vlan_trunk_diagnostics(args: Any, ctx: ToolContext, sim: NetworkSimulator) -> dict:
    return sim.vlan_trunk_diagnostics(args.device)


def get_router_interface_diagnostics(args: Any, ctx: ToolContext, sim: NetworkSimulator) -> dict:
    return sim.router_diagnostics(args.device, args.interface)


def test_connectivity(args: Any, ctx: ToolContext, sim: NetworkSimulator) -> dict:
    return sim.ping(args.source, args.destination, args.count)


def retrieve_knowledge(args: Any, ctx: ToolContext, sim: NetworkSimulator) -> dict:
    results = KnowledgeBase(ctx.knowledge_dir).search(args.query, args.top_k)
    return {"query": args.query, "results": results or [], "note": "Snippets come from local docs."}


def create_change_request(args: Any, ctx: ToolContext, sim: NetworkSimulator) -> dict:
    number = ctx.existing_change_requests + 1
    proposal = {
        "change_request_id": f"CR-{ctx.incident_id}-{number:03d}",
        "incident_id": ctx.incident_id,
        "device": args.device,
        "interface": args.interface,
        "action": args.action,
        "vlan": args.vlan,
        "preserve_existing": args.preserve_existing,
        "reason": args.reason,
        "evidence_ids": list(args.evidence_ids),
    }
    return {
        "status": "PROPOSED",
        "proposal": proposal,
        "cli_preview": cli_preview(proposal),
        "note": "This is a proposal only. Nothing was changed. A human must approve it.",
    }
