"""The terminal driver: approval prompt handling and the no-key message."""

import pytest

import main
from conftest import INC1001, DESCRIPTION
from fakes import ScriptedLLM
from src.graph import build_graph, open_checkpointer, thread_config
from src.tracing import Tracer


def test_drive_with_auto_reject_reports_pending(settings):
    saver = open_checkpointer(settings.checkpoint_db)
    tracer = Tracer(settings.trace_dir, "INC-CLI", quiet=True)
    app = build_graph(settings, ScriptedLLM(), checkpointer=saver, emit=tracer.event)
    cfg = thread_config("INC-CLI")
    first = {"incident_id": "INC-CLI", "description": DESCRIPTION, "scenario_file": str(INC1001)}
    main.drive(app, cfg, first, main.auto_decider(False), tracer)
    assert app.get_state(cfg).values["final_status"] == "PENDING"
    assert tracer.report_file.exists() and tracer.trace_file.exists()
    saver.conn.close()


def test_closing_the_prompt_pauses_instead_of_approving(monkeypatch):
    def raise_eof(*a, **k):
        raise EOFError
    monkeypatch.setattr(main.Prompt, "ask", raise_eof)
    payload = {"change": {"change_request_id": "CR-1", "device": "D", "interface": "I", "action": "a",
                          "vlan": 1, "preserve_existing": True, "reason": "r", "evidence_ids": ["x"]},
               "cli_preview": ["x"], "hash": "h", "critic_score": 90}
    assert main.ask_human(payload) is None


def test_run_without_key_prints_next_command(monkeypatch, settings):
    monkeypatch.setattr(main, "openai_key_present", lambda: False)
    args = main.build_parser().parse_args(["run", "--incident", "INC-1001", "--description", "x"])
    with pytest.raises(SystemExit) as exc:
        main.cmd_run(args, settings)
    assert exc.value.code == 2


def test_auto_flags_are_off_by_default():
    args = main.build_parser().parse_args(["run", "--incident", "I", "--description", "d"])
    assert args.auto_approve is False and args.auto_reject is False
    assert main.choose_decider(args) is main.ask_human
