"""End-to-end graph runs with the scripted fake LLM (offline)."""

from langgraph.types import Command

from conftest import INC1001, INC1002, INC1003, pending, start
from fakes import FixedOrderResearcher, ScriptedLLM, human
from src.agents.researcher import build_researcher
from src.guardrails import ESCALATED, PENDING, RESOLVED


def _approve(app, cfg, approved=True):
    payload = pending(app, cfg)[0].value
    app.invoke(Command(resume=human(approved, payload["hash"])), cfg)
    return app.get_state(cfg).values


def _network_tools(llm):
    return [t for t in llm.tool_sequence if t not in ("update_plan", "submit_report")]


def test_critic_rejects_then_approves_after_more_evidence(make_app):
    llm = ScriptedLLM()
    app = make_app(llm)
    cfg = start(app, "INC-1001", INC1001)
    state = app.get_state(cfg).values
    history = state["review_history"]
    assert len(history) == 2
    assert history[0]["approved"] is False and history[0]["missing_evidence"]
    assert history[1]["approved"] is True and history[1]["score"] >= 85
    assert pending(app, cfg), "graph must pause for human approval"

    final = _approve(app, cfg, True)
    assert final["approval"]["status"] == "APPROVED"
    assert final["execution_result"]["status"] == "EXECUTED"
    assert final["verification_result"]["success"] is True
    assert final["final_status"] == RESOLVED
    change = final["proposed_action"]
    assert (change["device"], change["action"], change["vlan"]) == ("SW1", "add_trunk_allowed_vlan", 20)
    record = final["execution_result"]["record"]
    assert record["before"]["allowed_vlans"] == [10] and record["after"]["allowed_vlans"] == [10, 20]
    for stage in ("PROPOSED", "APPROVED", "EXECUTED", "VERIFIED"):
        assert f"| {stage} |" in final["final_report"]


def test_every_evidence_item_cites_a_real_tool_call(make_app):
    app = make_app(ScriptedLLM())
    cfg = start(app, "INC-1001", INC1001)
    state = app.get_state(cfg).values
    ids = {r["id"] for r in state["tool_results"] if r["status"] == "ok"}
    assert state["evidence"] and all(e["tool_call_id"] in ids for e in state["evidence"])


def test_dynamic_tool_selection_differs_by_incident(make_app):
    llm_a, llm_b = ScriptedLLM(), ScriptedLLM()
    app_a, app_b = make_app(llm_a), make_app(llm_b)
    start(app_a, "INC-1001", INC1001)
    cfg_b = start(app_b, "INC-1002", INC1002)
    seq_a, seq_b = _network_tools(llm_a), _network_tools(llm_b)
    assert seq_a != seq_b
    # INC-1002: knowledge is looked up before the switch is checked; INC-1001 the other way round.
    assert seq_a.index("get_vlan_trunk_diagnostics") < seq_a.index("retrieve_knowledge")
    assert seq_b.index("retrieve_knowledge") < seq_b.index("get_vlan_trunk_diagnostics")
    proposal = app_b.get_state(cfg_b).values["proposed_action"]
    assert (proposal["device"], proposal["action"]) == ("R1", "no_shutdown_interface")
    assert _approve(app_b, cfg_b)["final_status"] == RESOLVED


def test_executor_accepts_any_tool_order(make_app):
    """The tool executor follows whatever order the model picks; nothing is fixed."""
    steps = [("retrieve_knowledge", {"query": "trunk"}), ("test_connectivity", {"source": "APP1", "destination": "PC1"}),
             ("get_device_inventory", {})]
    llm = ScriptedLLM()
    llm.researcher = FixedOrderResearcher(llm, steps)
    app = make_app(llm)
    cfg = start(app, "INC-ORDER", INC1001)
    tools = [r["tool"] for r in app.get_state(cfg).values["tool_results"] if r["attempt"] == 1]
    assert tools == ["retrieve_knowledge", "test_connectivity", "get_device_inventory"]


def test_escalation_after_three_rejections(make_app):
    events = []
    app = make_app(ScriptedLLM(critic_score=40), events=events)
    cfg = start(app, "INC-ESC", INC1001)
    state = app.get_state(cfg).values
    assert len(state["review_history"]) == 3
    assert state["final_status"] == ESCALATED
    assert not pending(app, cfg)
    assert state.get("approval") is None and state.get("execution_result") is None
    assert any(kind == "escalation" for kind, _ in events)


def test_code_overrides_critic_llm_approval(make_app):
    """The model says approved=True with a low score; code rejects it anyway."""
    app = make_app(ScriptedLLM(critic_score=70, critic_says_approved=True))
    cfg = start(app, "INC-OVR", INC1001)
    state = app.get_state(cfg).values
    assert all(h["approved"] is False and h["model_said_approved"] is True for h in state["review_history"])
    assert state["final_status"] == ESCALATED


def test_human_rejection_leaves_simulator_byte_for_byte_unchanged(make_app):
    app = make_app(ScriptedLLM())
    cfg = start(app, "INC-REJ", INC1001)
    sim_path = app.get_state(cfg).values["simulator_path"]
    before = open(sim_path, "rb").read()
    assert before == INC1001.read_bytes()
    final = _approve(app, cfg, approved=False)
    assert open(sim_path, "rb").read() == before
    assert final["approval"]["status"] == "REJECTED"
    assert final.get("execution_result") is None and final.get("verification_result") is None
    assert final["final_status"] == PENDING
    assert "RESOLVED" not in final["final_report"].split("**Final status:**")[1].splitlines()[0]


def test_failed_verification_never_gives_resolved(make_app):
    app = make_app(ScriptedLLM())
    cfg = start(app, "INC-1003", INC1003)
    final = _approve(app, cfg, True)
    assert final["execution_result"]["status"] == "EXECUTED"
    assert final["verification_result"]["success"] is False
    assert final["final_status"] == ESCALATED
    assert final["final_status"] != RESOLVED


def test_summarizer_cannot_claim_resolution_falsely(make_app):
    events = []
    app = make_app(ScriptedLLM(summary_claims_resolved=True), events=events)
    cfg = start(app, "INC-1003", INC1003)
    final = _approve(app, cfg, True)
    assert final["final_status"] == ESCALATED
    assert "Incident is RESOLVED" not in final["final_report"]
    assert any(kind == "warning" for kind, _ in events)


def test_mismatched_hash_from_human_blocks_execution(make_app):
    app = make_app(ScriptedLLM())
    cfg = start(app, "INC-HASH", INC1001)
    sim_path = app.get_state(cfg).values["simulator_path"]
    app.invoke(Command(resume=human(True, "0" * 64)), cfg)
    final = app.get_state(cfg).values
    assert final["execution_result"]["status"] == "REFUSED"
    assert open(sim_path, "rb").read() == INC1001.read_bytes()
    assert final["final_status"] == PENDING


def test_budget_exhaustion_forces_report(make_app):
    llm = ScriptedLLM()
    app = make_app(llm)
    start(app, "INC-BUDGET", INC1001)
    forced = [choice for names, choice in llm.bindings if choice == "submit_report"]
    assert forced, "after the attempt-1 budget is spent the Researcher must be forced to report"


def test_researcher_is_an_independent_runnable(settings):
    from langchain_core.runnables import Runnable
    llm = ScriptedLLM()
    researcher = build_researcher(llm, settings)
    assert isinstance(researcher, Runnable)
    update = researcher.invoke({"incident_id": "INC-X", "description": "test", "messages": [], "attempt_count": 1})
    assert update["research_phase"] == "tools"
