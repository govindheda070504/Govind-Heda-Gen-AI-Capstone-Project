"""The simulator computes results from the current state (nothing is hardcoded)."""

import shutil

from conftest import INC1001, INC1002, INC1003
from src.simulator import NetworkSimulator, change_hash


def _copy(tmp_path, scenario):
    target = tmp_path / "net.json"
    shutil.copyfile(scenario, target)
    return NetworkSimulator(target)


def test_same_vlan_works_cross_vlan_fails_in_inc1001(tmp_path):
    sim = _copy(tmp_path, INC1001)
    assert sim.ping("PC1", "PC2")["result"] == "SUCCESS"
    assert sim.ping("APP1", "APP2")["result"] == "SUCCESS"
    assert sim.ping("PC1", "APP1")["result"] == "FAILED"
    assert sim.ping("PC1", "10.10.10.1")["result"] == "SUCCESS"
    assert sim.ping("APP1", "10.20.20.1")["result"] == "FAILED"


def test_ping_changes_when_state_changes(tmp_path):
    sim = _copy(tmp_path, INC1001)
    change = {"change_request_id": "CR-T-001", "device": "SW1", "interface": "Gi1/0/24",
              "action": "add_trunk_allowed_vlan", "vlan": 20, "preserve_existing": True}
    sim.apply_change(change, {"status": "APPROVED", "hash": change_hash(change), "approved_by": "t"})
    fresh = NetworkSimulator(sim.path)
    assert fresh.ping("PC1", "APP1")["result"] == "SUCCESS"
    assert fresh.interface("SW1", "Gi1/0/24")["allowed_vlans"] == [10, 20]


def test_inc1002_subinterface_down_removes_route(tmp_path):
    sim = _copy(tmp_path, INC1002)
    diag = sim.router_diagnostics("R1")
    status = {i["interface"]: i["status"] for i in diag["interfaces"]}
    assert status["Gi0/0.20"] == "administratively down"
    assert "10.20.20.0/24" not in [r["network"] for r in diag["routing_table"]]
    assert sim.ping("PC1", "APP1")["result"] == "FAILED"


def test_inc1003_trunk_fix_alone_is_not_enough(tmp_path):
    sim = _copy(tmp_path, INC1003)
    change = {"change_request_id": "CR-T-001", "device": "SW1", "interface": "Gi1/0/24",
              "action": "add_trunk_allowed_vlan", "vlan": 20, "preserve_existing": True}
    sim.apply_change(change, {"status": "APPROVED", "hash": change_hash(change)})
    assert sim.ping("APP1", "10.20.20.1")["result"] == "SUCCESS"
    assert sim.ping("PC1", "APP1")["result"] == "FAILED"


def test_tools_never_expose_human_notes(tmp_path):
    sim = _copy(tmp_path, INC1001)
    outputs = str([sim.inventory(), sim.vlan_trunk_diagnostics("SW1"), sim.router_diagnostics("R1")])
    assert "notes_for_humans_only" not in outputs and "_meta" not in outputs
