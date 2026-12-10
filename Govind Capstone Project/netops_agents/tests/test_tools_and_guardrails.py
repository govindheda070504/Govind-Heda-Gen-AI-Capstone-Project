"""Tool allowlist, Pydantic argument validation, tool-call limits, citation guardrail."""

import shutil
from pathlib import Path

from langchain_core.messages import AIMessage

from conftest import INC1001
from src import guardrails
from src.agents.critic import automated_checks
from src.nodes.tool_executor import build_tool_executor
from src.state import new_counts
from src.tools.implementations import ToolContext
from src.tools.registry import AGENT_TOOL_ALLOWLIST, execute_tool, langchain_tools


def _ctx(tmp_path, known=None):
    target = tmp_path / "net.json"
    shutil.copyfile(INC1001, target)
    return ToolContext("INC-T", target, Path(__file__).parent.parent / "data/knowledge_base", set(known or []))


def _state(tmp_path, calls, counts=None, attempt=1):
    target = tmp_path / "net.json"
    shutil.copyfile(INC1001, target)
    return {"incident_id": "INC-T", "simulator_path": str(target), "attempt_count": attempt,
            "tool_call_counts": counts or new_counts(), "tool_results": [],
            "messages": [AIMessage(content="", tool_calls=calls)]}


def _call(i, name, **args):
    return {"id": f"c{i}", "name": name, "args": args, "type": "tool_call"}


def test_privileged_tool_is_not_offered_to_any_llm():
    for agent in AGENT_TOOL_ALLOWLIST:
        assert "apply_simulated_change" not in AGENT_TOOL_ALLOWLIST[agent]
    names = [t.name for t in langchain_tools("researcher")]
    assert "apply_simulated_change" not in names
    assert AGENT_TOOL_ALLOWLIST["critic"] == frozenset() and AGENT_TOOL_ALLOWLIST["summarizer"] == frozenset()


def test_tool_executor_blocks_tools_outside_allowlist(tmp_path, settings):
    node = build_tool_executor(settings, lambda *a, **k: None)
    state = _state(tmp_path, [_call(1, "apply_simulated_change", device="SW1"), _call(2, "delete_everything")])
    out = node(state)
    assert [r["status"] for r in out["tool_results"]] == ["blocked", "blocked"]
    assert out["tool_call_counts"]["total"] == 0


def test_argument_validation_rejects_unknown_names(tmp_path):
    ctx = _ctx(tmp_path)
    assert execute_tool("get_vlan_trunk_diagnostics", {"device": "SW9"}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("get_vlan_trunk_diagnostics", {"device": "R1"}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("get_router_interface_diagnostics", {"device": "R1", "interface": "Gi9/9"}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("test_connectivity", {"source": "PC1", "destination": "8.8.8.8"}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("get_device_inventory", {"unexpected": 1}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("get_vlan_trunk_diagnostics", {"device": "SW1"}, ctx)["status"] == "ok"


def test_change_request_validation(tmp_path):
    inv = "c1"
    ctx = _ctx(tmp_path, known={inv})
    base = {"device": "SW1", "interface": "Gi1/0/24", "action": "add_trunk_allowed_vlan", "vlan": 20,
            "preserve_existing": True, "reason": "Carry the missing VLAN on the trunk.", "evidence_ids": [inv]}
    assert execute_tool("create_change_request", {**base, "vlan": 999}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("create_change_request", {**base, "interface": "Gi1/0/99"}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("create_change_request", {**base, "preserve_existing": False}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("create_change_request", {**base, "evidence_ids": ["made-up"]}, ctx)["status"] == "invalid_arguments"
    assert execute_tool("create_change_request", {**base, "action": "erase_config"}, ctx)["status"] == "invalid_arguments"
    good = execute_tool("create_change_request", base, ctx)
    assert good["status"] == "ok" and good["output"]["status"] == "PROPOSED"
    # A proposal never changes the network file.
    assert (tmp_path / "net.json").read_bytes() == INC1001.read_bytes()


def test_per_attempt_budget_is_enforced(tmp_path, settings):
    node = build_tool_executor(settings, lambda *a, **k: None)  # attempt 1 budget = 3
    calls = [_call(i, "get_device_inventory") for i in range(5)]
    out = node(_state(tmp_path, calls))
    assert [r["status"] for r in out["tool_results"]] == ["ok", "ok", "ok", "blocked", "blocked"]
    assert out["tool_call_counts"]["attempt"] == 3


def test_total_budget_is_enforced(tmp_path, settings):
    settings.max_tool_calls_total = 4
    node = build_tool_executor(settings, lambda *a, **k: None)
    calls = [_call(i, "get_device_inventory") for i in range(3)]
    out = node(_state(tmp_path, calls, counts={"attempt": 0, "total": 3, "turns": 0}, attempt=2))
    assert [r["status"] for r in out["tool_results"]] == ["ok", "blocked", "blocked"]


def test_invalid_calls_still_use_budget(tmp_path, settings):
    """Bounded retries: a model cannot loop forever on bad arguments."""
    node = build_tool_executor(settings, lambda *a, **k: None)
    calls = [_call(i, "get_vlan_trunk_diagnostics", device="NOPE") for i in range(4)]
    out = node(_state(tmp_path, calls))
    assert [r["status"] for r in out["tool_results"]] == ["invalid_arguments"] * 3 + ["blocked"]


def test_citation_guardrail_flags_fake_tool_call_ids():
    results = [{"id": "real-1", "tool": "get_device_inventory", "status": "ok", "output": {}}]
    report = {"evidence": [{"tool_call_id": "real-1", "finding": "x"}, {"tool_call_id": "fake-9", "finding": "y"}],
              "probable_root_causes": [], "proposed_change_request_id": None}
    issues = guardrails.citation_issues(report, results)
    assert any("fake-9" in i for i in issues) and not any("real-1" in i for i in issues)
    checks = automated_checks(report, results)
    assert "Cited vlan_trunk evidence" in checks["missing_evidence"]
    assert checks["critical_issues"]


def test_final_decision_rule():
    assert guardrails.final_decision(85, [], 85) is True
    assert guardrails.final_decision(84, [], 85) is False
    assert guardrails.final_decision(99, ["unsafe"], 85) is False
