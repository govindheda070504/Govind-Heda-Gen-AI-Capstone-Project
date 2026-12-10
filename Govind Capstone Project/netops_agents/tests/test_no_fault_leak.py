"""The injected faults must exist ONLY in the scenario data files.

They must not appear in agent prompts, tool descriptions, knowledge docs,
or source code (no hardcoded diagnosis).
"""

import json
from pathlib import Path

from conftest import INC1001, ROOT, start
from fakes import ScriptedLLM
from src.agents import prompts
from src.tools.registry import TOOL_SPECS, langchain_tools

# Exact fault details from the scenario files (device-specific names and fixes).
FAULT_MARKERS = [
    "Gi1/0/24", "Gi0/0.20", "allowed vlan add 20", "VLAN 20 missing", "VLAN 20 is missing",
    "allowed_vlans\": [10]", "10.20.20.254", "only VLAN 10", "SW1", "R1 ",
]


def _texts_given_to_agents() -> list[str]:
    texts = [prompts.RESEARCHER_SYSTEM_PROMPT, prompts.CRITIC_SYSTEM_PROMPT, prompts.SUMMARIZER_SYSTEM_PROMPT,
             prompts.BUDGET_EXHAUSTED_NOTICE, prompts.NO_TOOL_NUDGE]
    for spec in TOOL_SPECS.values():
        texts.append(spec.description)
        texts.append(json.dumps(spec.args_schema.model_json_schema()))
    texts += [t.description for t in langchain_tools("researcher")]
    return texts


def test_prompts_and_tool_descriptions_have_no_fault_details():
    for text in _texts_given_to_agents():
        for marker in FAULT_MARKERS:
            assert marker not in text, f"fault marker {marker!r} leaked into: {text[:80]}"


def test_knowledge_base_has_no_incident_specific_details():
    for doc in (ROOT / "data" / "knowledge_base").glob("*.md"):
        text = doc.read_text()
        for marker in FAULT_MARKERS:
            assert marker not in text, f"{marker!r} found in {doc.name}"


def test_source_code_has_no_hardcoded_diagnosis():
    for path in list((ROOT / "src").rglob("*.py")) + [ROOT / "main.py"]:
        text = path.read_text()
        for marker in ["Gi1/0/24", "Gi0/0.20", "allowed vlan add 20", "10.20.20.254"]:
            assert marker not in text, f"{marker!r} hardcoded in {path.relative_to(ROOT)}"


def test_system_prompts_sent_during_a_run_contain_no_fault(make_app):
    llm = ScriptedLLM()
    app = make_app(llm)
    start(app, "INC-1001", INC1001)
    from langchain_core.messages import SystemMessage
    system_texts = {m.content for prompt in llm.prompts for m in prompt if isinstance(m, SystemMessage)}
    assert system_texts
    for text in system_texts:
        for marker in FAULT_MARKERS:
            assert marker not in text
