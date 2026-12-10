"""SQLite checkpointing: retrieve state, resume after a 'restart', independent threads."""

from langgraph.types import Command

from conftest import INC1001, INC1002, pending, start
from fakes import ScriptedLLM, human
from src.graph import build_graph, open_checkpointer, thread_config
from src.guardrails import RESOLVED


def test_resume_after_restart_and_retrieve_state(settings):
    # Process 1: run until the approval pause, then "crash" (close the DB).
    saver1 = open_checkpointer(settings.checkpoint_db)
    app1 = build_graph(settings, ScriptedLLM(), checkpointer=saver1)
    cfg = start(app1, "INC-1001", INC1001)
    assert pending(app1, cfg)
    saver1.conn.close()

    # Process 2: brand-new connection and graph object, same database file.
    saver2 = open_checkpointer(settings.checkpoint_db)
    app2 = build_graph(settings, ScriptedLLM(), checkpointer=saver2)
    snapshot = app2.get_state(cfg)
    assert snapshot.next == ("human_approval",)
    assert snapshot.values["incident_id"] == "INC-1001"
    assert snapshot.values["proposed_action"]["change_request_id"].startswith("CR-INC-1001-")
    payload = pending(app2, cfg)[0].value
    app2.invoke(Command(resume=human(True, payload["hash"])), cfg)
    assert app2.get_state(cfg).values["final_status"] == RESOLVED
    saver2.conn.close()


def test_two_independent_incident_threads(settings):
    saver = open_checkpointer(settings.checkpoint_db)
    app = build_graph(settings, ScriptedLLM(), checkpointer=saver)
    cfg1 = start(app, "INC-1001", INC1001)
    cfg2 = start(app, "INC-1002", INC1002)

    # Reject INC-1001, approve INC-1002.
    app.invoke(Command(resume=human(False, pending(app, cfg1)[0].value["hash"])), cfg1)
    app.invoke(Command(resume=human(True, pending(app, cfg2)[0].value["hash"])), cfg2)
    s1, s2 = app.get_state(cfg1).values, app.get_state(cfg2).values

    assert s1["final_status"] == "PENDING" and s2["final_status"] == RESOLVED
    assert s1["simulator_path"] != s2["simulator_path"]
    assert open(s1["simulator_path"], "rb").read() == INC1001.read_bytes()
    assert s1["proposed_action"]["action"] != s2["proposed_action"]["action"]
    threads = {c.config["configurable"]["thread_id"] for c in saver.list(None)}
    assert {"INC-1001", "INC-1002"} <= threads
    assert app.get_state(thread_config("INC-NONE")).values == {}
    saver.conn.close()
