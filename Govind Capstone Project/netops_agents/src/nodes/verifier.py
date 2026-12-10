"""Verification node (plain Python, not an LLM).

After a change, re-run the diagnostics and the connectivity tests on the
CURRENT simulator state. Checks:
- the approved change is in effect,
- nothing that existed before the change was removed,
- every pair of endpoints can ping each other (same VLAN and across VLANs).
Verification passes only if every check passes.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
from typing import Any, Callable

from src.config import Settings
from src.simulator import NetworkSimulator
from src.tools.implementations import ToolContext
from src.tools.registry import execute_tool


def build_verifier(settings: Settings, emit: Callable[..., None]) -> Callable:
    def verifier(state: dict[str, Any]) -> dict[str, Any]:
        path = Path(state["simulator_path"])
        sim = NetworkSimulator(path)
        ctx = ToolContext(incident_id=state["incident_id"], simulator_path=path, knowledge_dir=settings.knowledge_dir)
        results, checks = [], []

        def run(name: str, args: dict) -> dict:
            call_id = f"verify-{len(results) + 1}"
            result = execute_tool(name, args, ctx)
            results.append({"id": call_id, "tool": name, "args": args, "status": result["status"],
                            "output": result.get("output"), "error": result.get("error"), "attempt": "verification"})
            return {"id": call_id, **result}

        for switch in sim.switches():
            run("get_vlan_trunk_diagnostics", {"device": switch})
        for router in sim.routers():
            run("get_router_interface_diagnostics", {"device": router})

        record = (state.get("execution_result") or {}).get("record", {})
        if record:
            current = sim.interface(record["device"], record["interface"])
            in_effect = all(current.get(k) == v for k, v in record["after"].items())
            checks.append({"name": f"Approved change in effect on {record['device']} {record['interface']}",
                           "passed": in_effect, "evidence_id": results[0]["id"] if results else None})
            before_vlans = set(record["before"].get("allowed_vlans", []))
            if before_vlans:
                kept = before_vlans <= set(current.get("allowed_vlans", []))
                checks.append({"name": f"Previously allowed VLANs {sorted(before_vlans)} still allowed",
                               "passed": kept, "evidence_id": results[0]["id"] if results else None})

        for src, dst in combinations(sorted(sim.endpoints), 2):
            ping = run("test_connectivity", {"source": src, "destination": dst})
            passed = ping["status"] == "ok" and ping["output"]["result"] == "SUCCESS"
            checks.append({"name": f"Ping {src} -> {dst}", "passed": passed, "evidence_id": ping["id"]})

        success = bool(checks) and all(c["passed"] for c in checks)
        emit("verification", success=success, checks=checks)
        verification = {"success": success, "checks": checks}
        stage = "VERIFIED" if success else "VERIFICATION_FAILED"
        return {"verification_result": verification, "tool_results": results,
                "action_history": [{"stage": stage, "failed_checks": [c["name"] for c in checks if not c["passed"]]}]}

    return verifier
