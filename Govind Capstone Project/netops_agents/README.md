# Agentic Network Troubleshooting Assistant

A terminal app where three AI agents investigate a network incident, propose a fix,
wait for a human to say yes or no, apply the fix to a **local JSON simulator only**,
check the result, and write a short incident report.

> This is a simulated training exercise. It never connects to a real device.
> Every change is written to a JSON file in `data/runtime/`.

New to this? Read [LEARN.md](LEARN.md) first.

---

## 1. Setup (exact commands)

Run these from the project folder:

```bash
cd ~/Govind/"Govind Capstone Project"/netops_agents

# Create and activate the virtual environment (Python 3.12)
python3 -m venv .venv
source .venv/bin/activate

# Install the pinned versions
pip install -r requirements.txt
```

Add your OpenAI key (only you should do this):

```bash
cp .env.example .env
open -e .env        # or: nano .env
```

Change the line `OPENAI_API_KEY=sk-your-key-here` to your real key, then save.
`.env` is listed in `.gitignore`, so it will not be committed.

## 2. Run the tests (offline, no key needed)

```bash
source .venv/bin/activate
python -m pytest -q
```

Expected result: `41 passed`. The tests use a scripted fake LLM, so they never call OpenAI.

## 3. Run the app (needs your key)

Investigate INC-1001 and stop at the approval prompt:

```bash
source .venv/bin/activate
python main.py run --incident INC-1001 --description "Employees in VLAN 10 cannot access application servers in VLAN 20. Devices inside each VLAN can talk to each other."
```

When the approval prompt appears, type `y` to apply the change to the simulator or `n` to reject it.

Other incidents:

```bash
python main.py run --incident INC-1002 --scenario data/scenarios/inc1002_scenario.json --description "Employees in VLAN 10 cannot access application servers in VLAN 20."
python main.py run --incident INC-1003 --scenario data/scenarios/inc1003_scenario.json --description "Employees in VLAN 10 cannot access application servers in VLAN 20."
```

Other commands:

```bash
python main.py resume --incident INC-1001        # continue after a pause or restart
python main.py show-state --incident INC-1001    # show saved state (add --json for everything)
python main.py list-threads                      # list all saved incidents
python main.py run --incident INC-1001 --description "..." --reset   # start over
```

Test-only flags (never default; for scripted runs only):
`--auto-approve` and `--auto-reject`.

Each run writes:
- `traces/<INCIDENT>.trace.jsonl`: every step as one JSON line
- `traces/<INCIDENT>_final_report.md`: the final report

## 4. Offline demo (no key needed)

```bash
python demo_offline.py
```

This runs the real graph with the scripted fake LLM for four scenarios and writes
`traces/offline_demo/`. It shows the workflow mechanics. It does **not** show real AI
reasoning. Use step 3 with your key for that.

---

## 5. Project layout

```
netops_agents/
  main.py                 terminal commands (run, resume, show-state, list-threads)
  demo_offline.py         offline demo with the scripted LLM
  .env.example            settings template (no real key)
  requirements.txt        pinned library versions
  data/
    scenarios/            one JSON file per incident (the fault lives ONLY here)
    knowledge_base/       generic troubleshooting docs (no incident answers)
    runtime/              per-incident working copy of the simulator (created at run time)
  src/
    config.py             settings from .env
    simulator.py          the simulated network (ping, diagnostics, safe apply)
    knowledge.py          keyword search of the docs (TF-IDF)
    schemas.py            structured forms for report, critic review, summary
    state.py              the shared case folder (LangGraph state)
    guardrails.py         code-based safety checks (citations, budget, approval rule)
    tracing.py            terminal output and trace files
    llm.py                creates the OpenAI model
    graph.py              the workflow map (which node runs next)
    agents/               Researcher, Critic, Summarizer and their prompts
    nodes/                plain-Python steps: intake, tool executor, router,
                          approval, executor, verifier, escalation
    tools/                tool schemas, registry (allowlist), implementations,
                          privileged change tool (not offered to any LLM)
  tests/                  41 offline tests
  traces/                 sample traces and reports
  checkpoints/            SQLite database of saved incident state (created at run time)
```

## 6. Settings (`.env`)

| Setting | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | (required) | Your key. Never printed or logged. |
| `OPENAI_MODEL` | `gpt-5.4-mini` | Which OpenAI model to use |
| `OPENAI_TEMPERATURE` | empty | Leave empty unless your model accepts it |
| `APPROVAL_THRESHOLD` | `85` | Critic score needed for approval |
| `MAX_RESEARCH_ATTEMPTS` | `3` | Rejections before escalation |
| `ATTEMPT_TOOL_BUDGETS` | `3,12,12` | Tool calls allowed per attempt (attempt 1 is small on purpose) |
| `MAX_TOOL_CALLS_PER_ATTEMPT` | `12` | Limit for attempts beyond the list |
| `MAX_TOOL_CALLS_TOTAL` | `30` | Limit across all attempts |
| `MAX_RESEARCHER_TURNS_PER_ATTEMPT` | `15` | Safety cap on model turns |
| `SCENARIO` | `data/scenarios/inc1001_scenario.json` | Default scenario file |
| `CHECKPOINT_DB` | `checkpoints/netops_checkpoints.sqlite` | SQLite database path |
| `TRACE_DIR` | `traces` | Where traces go |

## 7. Status meanings

| Status | When |
|---|---|
| `RESOLVED (SIMULATED)` | Approved change was applied to the simulator AND all verification checks passed |
| `PENDING` | Human rejected the change, or no change was proposed. Nothing was applied. |
| `ESCALATED` | Critic rejected every attempt, or verification failed after the change |

## 8. Important notes

- The OpenAI calls were **not yet run live** in this build (no key was provided). The
  offline tests and the offline demo cover all the code paths with a scripted model.
  The first live run may reveal prompt or model-specific differences; check the trace file.
- If you change scenarios, the Researcher must discover the fault through tools. Do not
  add fault details to prompts, tool descriptions or docs; a test checks this.
