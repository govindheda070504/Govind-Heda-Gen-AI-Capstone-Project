# Acceptance Checklist

How to read this table: each requirement maps to the file(s) that implement it and
the test(s) that prove it. Run `python -m pytest -q` to re-check all of them (41 tests).

**Status key**
- **Proven (offline)**: a test passes with the scripted fake LLM.
- **Built, needs live run**: the code is in place, but it was not yet exercised with the real OpenAI model because no key was provided.

## Build and technology

| # | Requirement | Proof | Status |
|---|---|---|---|
| 1 | Python only, OpenAI as the model provider | `src/llm.py` (`ChatOpenAI`), `requirements.txt` | Built, needs live run |
| 2 | LangChain Runnables and LangGraph orchestration | `src/agents/*.py` (each is a `RunnableLambda`), `src/graph.py` (`StateGraph`); `test_workflow.py::test_researcher_is_an_independent_runnable` | Proven (offline) |
| 3 | Library versions checked before use, pinned | `requirements.txt` (pinned versions); APIs checked by reading signatures of `interrupt`, `Command`, `SqliteSaver`, `bind_tools`, `with_structured_output` in the installed packages | Built |
| 4 | No connection to any real device | `src/simulator.py` reads and writes only a local JSON file; no network sockets are used anywhere in `src/` | Proven by code review |
| 5 | Human approval required for every change | `src/nodes/approval.py` (`interrupt`), `src/nodes/executor.py`; `test_workflow.py::test_human_rejection_leaves_simulator_byte_for_byte_unchanged` | Proven (offline) |
| 6 | Fault only in the simulator data file | `data/scenarios/*.json`; `test_no_fault_leak.py::test_source_code_has_no_hardcoded_diagnosis` and `test_knowledge_base_has_no_incident_specific_details` | Proven (offline) |
| 7 | No fault details in any prompt, tool description, or knowledge text | `test_no_fault_leak.py::test_prompts_and_tool_descriptions_have_no_fault_details`, `test_system_prompts_sent_during_a_run_contain_no_fault` | Proven (offline) |
| 8 | Modular, each agent independently invocable | `src/agents/researcher.py`, `critic.py`, `summarizer.py`; `test_workflow.py::test_researcher_is_an_independent_runnable` | Proven (offline) |
| 9 | API keys never in files or logs | `src/config.py` (`openai_key_present` only checks existence), `src/tracing.py` (`redact`), `.gitignore` (`.env`), `.env.example` (placeholder only) | Built; redaction not separately tested |

## Agents

| # | Requirement | Proof | Status |
|---|---|---|---|
| 10 | Researcher plans, selects tools dynamically, adapts | `src/agents/researcher.py`, `src/agents/prompts.py`; `test_workflow.py::test_dynamic_tool_selection_differs_by_incident`, `test_executor_accepts_any_tool_order` | Proven (offline, scripted); live adaptation needs live run |
| 11 | Researcher retrieves documentation with source file names | `src/knowledge.py`, `src/tools/implementations.py::retrieve_knowledge`; each snippet carries `source` | Built; search results not separately unit-tested |
| 12 | Researcher report has root causes, cited evidence, action, verification | `src/schemas.py::ResearchReport`; `test_workflow.py::test_every_evidence_item_cites_a_real_tool_call` | Proven (offline) |
| 13 | Critic returns score, approved, missing_evidence, critical_issues, feedback (Pydantic) | `src/schemas.py::CriticReview` | Built |
| 14 | Code overrides the model's approval (score >= threshold and no critical issues) | `src/guardrails.py::final_decision`, `src/agents/critic.py`; `test_workflow.py::test_code_overrides_critic_llm_approval`, `test_tools_and_guardrails.py::test_final_decision_rule` | Proven (offline) |
| 15 | Critic rejection goes back to Researcher; revision then approval | `src/agents/critic.py`, `src/graph.py`; `test_workflow.py::test_critic_rejects_then_approves_after_more_evidence` | Proven (offline) |
| 16 | Escalation after MAX_RESEARCH_ATTEMPTS (3) rejections | `src/nodes/escalation.py`, `src/nodes/router.py`; `test_workflow.py::test_escalation_after_three_rejections` | Proven (offline) |
| 17 | Summarizer distinguishes PROPOSED / APPROVED / EXECUTED / VERIFIED | `src/agents/summarizer.py::lifecycle_rows`, `render_markdown`; `test_workflow.py::test_critic_rejects_then_approves_after_more_evidence` (checks each stage appears) | Proven (offline) |
| 18 | Summarizer reports RESOLVED (SIMULATED) only when verification passed; no unsupported claims | `src/guardrails.py::determine_final_status`, `summary_claims_resolution`; `test_workflow.py::test_summarizer_cannot_claim_resolution_falsely`, `test_failed_verification_never_gives_resolved` | Proven (offline) |

## Safety and control

| # | Requirement | Proof | Status |
|---|---|---|---|
| 19 | Tool allowlist per agent | `src/tools/registry.py::AGENT_TOOL_ALLOWLIST`, `src/nodes/tool_executor.py`; `test_tools_and_guardrails.py::test_tool_executor_blocks_tools_outside_allowlist` | Proven (offline) |
| 20 | Pydantic argument validation; reject unknown devices, interfaces, VLANs | `src/tools/schemas.py`; `test_tools_and_guardrails.py::test_argument_validation_rejects_unknown_names`, `test_change_request_validation` | Proven (offline) |
| 21 | apply_simulated_change not available to the LLM | `src/tools/privileged.py` (not in `TOOL_SPECS`); `test_tools_and_guardrails.py::test_privileged_tool_is_not_offered_to_any_llm` | Proven (offline) |
| 22 | Per-attempt and total tool-call limits, bounded retries, forced report when budget exhausted | `src/guardrails.py::budget_remaining`, `src/nodes/tool_executor.py`, `src/agents/researcher.py`; `test_tools_and_guardrails.py::test_per_attempt_budget_is_enforced`, `test_total_budget_is_enforced`, `test_invalid_calls_still_use_budget`; `test_workflow.py::test_budget_exhaustion_forces_report` | Proven (offline) |
| 23 | Every evidence item must cite a real tool_call_id | `src/guardrails.py::citation_issues`, `src/agents/critic.py::automated_checks`; `test_tools_and_guardrails.py::test_citation_guardrail_flags_fake_tool_call_ids` | Proven (offline) |
| 24 | Approval tied to hash of exact change | `src/simulator.py::change_hash`, `src/nodes/approval.py`; `test_executor_safety.py::test_mismatched_hash_is_refused`, `test_workflow.py::test_mismatched_hash_from_human_blocks_execution` | Proven (offline) |
| 25 | Executor refuses without approval, on hash mismatch, or duplicate (idempotency key) | `src/tools/privileged.py`, `src/simulator.py::apply_change`, `src/nodes/executor.py`; `test_executor_safety.py` (all 5 tests) | Proven (offline) |
| 26 | Human rejection: skip execution, state unchanged (proven), report PENDING | `test_workflow.py::test_human_rejection_leaves_simulator_byte_for_byte_unchanged`; `src/guardrails.py::determine_final_status` | Proven (offline) |
| 27 | Failed verification never produces RESOLVED | `src/nodes/verifier.py`, `src/guardrails.py`; `test_workflow.py::test_failed_verification_never_gives_resolved` (INC-1003) | Proven (offline) |

## Workflow, state and persistence

| # | Requirement | Proof | Status |
|---|---|---|---|
| 28 | Shared state with reducers (all listed keys) | `src/state.py::IncidentState` (`add_messages`, `operator.add` reducers) | Built |
| 29 | Accept incident ID and description, initialise state | `src/nodes/intake.py`; `main.py::cmd_run` | Built; exercised by all workflow tests |
| 30 | Human approval via LangGraph interrupt; y/n in terminal showing exact change | `src/nodes/approval.py`, `main.py::ask_human` | Proven (offline via resume); terminal prompt tested via `test_cli.py::test_closing_the_prompt_pauses_instead_of_approving` |
| 31 | Simulated change executor then re-run diagnostics and connectivity | `src/nodes/executor.py`, `src/nodes/verifier.py` | Proven (offline) |
| 32 | SQLite checkpointer, thread_id = incident ID | `src/graph.py::open_checkpointer`, `thread_config`; `test_checkpoint.py` | Proven (offline) |
| 33 | Retrieve saved state (`show-state`) | `main.py::cmd_show_state` | Built; manual check only |
| 34 | List threads (`list-threads`) | `main.py::cmd_list_threads` | Built; manual check only (`python main.py list-threads`) |
| 35 | Resume after restart | `main.py::cmd_resume`; `test_checkpoint.py::test_resume_after_restart_and_retrieve_state` | Proven (offline, graph level). CLI `resume` not separately tested |
| 36 | Two independent incident threads | `test_checkpoint.py::test_two_independent_incident_threads`; `test_workflow.py::test_dynamic_tool_selection_differs_by_incident` | Proven (offline) |
| 37 | Configurable settings in config.py and .env | `src/config.py`, `.env.example` | Built |

## CLI and output

| # | Requirement | Proof | Status |
|---|---|---|---|
| 38 | `run --incident ... --description ... [--scenario]` | `main.py::build_parser`, `cmd_run` | Built; `run` without a key exits with code 2 and prints the setup message (`test_cli.py::test_run_without_key_prints_next_command` checks the exit code only) |
| 39 | `resume --incident` | `main.py::cmd_resume` | Built |
| 40 | `show-state --incident` | `main.py::cmd_show_state` | Built |
| 41 | `list-threads` | `main.py::cmd_list_threads` | Built |
| 42 | `--auto-approve` / `--auto-reject` test-only, off by default | `main.py::choose_decider`; `test_cli.py::test_auto_flags_are_off_by_default` | Proven (offline) |
| 43 | Visible progress: plan, tool calls, observations, critic, approval, execution, verification, report | `src/tracing.py`; sample output in `traces/offline_demo/` | Proven (offline demo) |
| 44 | Rich library output and trace file in `traces/` | `src/tracing.py`, `traces/offline_demo/*.trace.jsonl` | Proven (offline demo) |

## Deliverables

| # | Deliverable | Where | Status |
|---|---|---|---|
| 45 | Modular source code | `src/`, `main.py` | Done |
| 46 | Simulated network data | `data/scenarios/` (INC-1001, INC-1002, INC-1003) | Done |
| 47 | `.env.example` (no real key) | `.env.example` | Done |
| 48 | README with exact setup and run commands | `README.md` | Done |
| 49 | Test scenarios | `tests/` (41 tests) | Done |
| 50 | Sample execution traces and final reports, generated by running the app | Live (real OpenAI): `traces/INC-1001*`, `traces/INC-1001-REJECTED*`, `traces/INC-1002*`, `traces/INC-1003*`. Offline (scripted LLM): `traces/offline_demo/` | Done |
| 51 | LEARN.md | `LEARN.md` | Done |
| 52 | ACCEPTANCE_CHECKLIST.md | this file | Done |

## Live results (real OpenAI model, `gpt-5.4-mini`)

| Run | Tool order chosen by the model | Critic scores | Human | Result |
|---|---|---|---|---|
| INC-1001 | inventory, VLAN/trunk, router, 3x ping, knowledge, change request | 74 REJECTED, 94 APPROVED | `y` typed at the prompt | RESOLVED (SIMULATED); trunk `[10]` to `[10, 20]`; all checks passed |
| INC-1001-REJECTED | inventory, VLAN/trunk, router, knowledge, 2x ping, change request | 72 REJECTED, 98 APPROVED | `--auto-reject` | PENDING; simulator file byte-identical to the original scenario (checked with `cmp`) |
| INC-1002 | inventory, **knowledge**, VLAN/trunk, router (twice), 2x ping, knowledge, change request | 74 REJECTED, 95 APPROVED | `--auto-approve` | RESOLVED (SIMULATED); fix was `no_shutdown_interface` on the router, not a trunk change |
| INC-1003 | inventory, VLAN/trunk, router, 2x ping, knowledge, change request, ping | 78 REJECTED, 92 REJECTED, 92 APPROVED | `--auto-approve` | ESCALATED; trunk fix applied but 4 cross-VLAN pings still failed, so never RESOLVED |

What this proves live:
- **Rejection and revision without hardcoding**: every run was rejected on attempt 1 because the 3-call budget left no room for ping and knowledge evidence.
- **Dynamic tool selection**: INC-1002 chose a different tool path from INC-1001 (it read the docs second).
- **Code, not the model, decides**: in INC-1003 attempt 2 the model said `approved=True` with score 92, but code overrode it (trace `critic` event: "Code override ...") because the code-checked checklist had no cited connectivity evidence.
- **Citation guardrail**: in INC-1003 attempt 1 the report cited two tool calls that had been blocked by the budget, and code flagged them as "not a successful tool result".
- **Failed verification is never RESOLVED**: INC-1003.
- **Other checks**: a scan found no API-key-like strings in traces, data, source, or docs (only the `sk-your-key-here` placeholder).

Known cosmetic issues (not safety issues):
- `Waiting for human approval ...` prints twice, because LangGraph re-runs the approval node when it resumes after the pause. The `approval_request` event therefore appears twice in each trace.
- The Summarizer sometimes writes a filler line such as "No additional steps provided in the case file."

`list-threads` and `show-state` were run on the live data and show all four incidents with the right statuses (the `show-state` output includes the full action history, ending `... EXECUTED -> VERIFICATION_FAILED -> REPORTED` for INC-1003).

Not run live: the CLI `resume` command after a real restart (covered offline in `test_checkpoint.py`).
