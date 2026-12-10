"""Unapproved, mismatched-hash and duplicate changes are blocked."""

import shutil

from conftest import INC1001
from src.nodes.executor import build_executor
from src.simulator import change_hash
from src.tools.privileged import apply_simulated_change

CHANGE = {"change_request_id": "CR-T-001", "incident_id": "INC-T", "device": "SW1", "interface": "Gi1/0/24",
          "action": "add_trunk_allowed_vlan", "vlan": 20, "preserve_existing": True,
          "reason": "test", "evidence_ids": ["c1"]}


def _net(tmp_path):
    target = tmp_path / "net.json"
    shutil.copyfile(INC1001, target)
    return target


def test_no_approval_is_refused(tmp_path):
    path = _net(tmp_path)
    assert apply_simulated_change(path, CHANGE, None)["status"] == "REFUSED"
    assert apply_simulated_change(path, CHANGE, {"status": "REJECTED", "hash": change_hash(CHANGE)})["status"] == "REFUSED"
    assert path.read_bytes() == INC1001.read_bytes()


def test_mismatched_hash_is_refused(tmp_path):
    path = _net(tmp_path)
    approval = {"status": "APPROVED", "hash": change_hash(CHANGE)}
    tampered = {**CHANGE, "vlan": 10}
    result = apply_simulated_change(path, tampered, approval)
    assert result["status"] == "REFUSED" and "hash" in result["reason"]
    assert path.read_bytes() == INC1001.read_bytes()


def test_duplicate_is_refused(tmp_path):
    path = _net(tmp_path)
    approval = {"status": "APPROVED", "hash": change_hash(CHANGE)}
    assert apply_simulated_change(path, CHANGE, approval)["status"] == "EXECUTED"
    after_first = path.read_bytes()
    second = apply_simulated_change(path, CHANGE, approval)
    assert second["status"] == "REFUSED" and "already applied" in second["reason"]
    assert path.read_bytes() == after_first


def test_executor_node_refuses_duplicate_from_history(tmp_path):
    path = _net(tmp_path)
    key = change_hash(CHANGE)
    node = build_executor(lambda *a, **k: None)
    state = {"proposed_action": CHANGE, "approval": {"status": "APPROVED", "hash": key},
             "simulator_path": str(path), "action_history": [{"stage": "EXECUTED", "idempotency_key": key}]}
    assert node(state)["execution_result"]["status"] == "REFUSED"
    assert path.read_bytes() == INC1001.read_bytes()


def test_executor_node_applies_only_exact_approved_change(tmp_path):
    path = _net(tmp_path)
    node = build_executor(lambda *a, **k: None)
    state = {"proposed_action": CHANGE, "approval": {"status": "APPROVED", "hash": change_hash(CHANGE)},
             "simulator_path": str(path), "action_history": []}
    out = node(state)["execution_result"]
    assert out["status"] == "EXECUTED"
    assert out["record"]["before"]["allowed_vlans"] == [10]
    assert out["record"]["after"]["allowed_vlans"] == [10, 20]
