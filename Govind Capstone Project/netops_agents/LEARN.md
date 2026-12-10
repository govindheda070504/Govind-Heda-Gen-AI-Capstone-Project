# LEARN.md: How This App Works (Plain English)

This guide assumes you know nothing about programming, AI, or networking.
Read it top to bottom once. Then keep it open while you look at the code.

---

## Part 1: The big picture

### What problem does the app solve?

Imagine a company office with two groups of people:
- **Employees** (in one department, "VLAN 10")
- **Application servers** (in another department, "VLAN 20")

Employees can talk to each other. Servers can talk to each other. But employees
cannot reach the servers. That is the **incident** (a problem report).

The app does what a skilled network engineer would do:
1. Look at the equipment.
2. Test whether traffic gets through.
3. Find the broken part.
4. Suggest a fix.
5. Ask a human boss "may I do this?"
6. Make the fix (in a pretend copy of the network, never a real one).
7. Test again to check the fix worked.
8. Write a short report.

### The three AI agents

An **agent** is a program that uses an AI language model (here, OpenAI's model) to
make decisions. Our app has three of them. Think of them as three people in an office:

| Agent | Job | Real-life analogy |
|---|---|---|
| **Researcher** | Investigates. Picks which tests to run and reads the results. | A detective who gathers clues |
| **Critic** | Reviews the detective's report and gives it a score. | A senior editor checking a news story |
| **Summarizer** | Writes the final, short incident report. | A clerk who writes the official case summary |

### The "no-AI" helpers

Not everything is an AI. Some steps are plain Python code, because code is more
reliable for rules such as "never do this twice". These are the **nodes** that
are not agents: the tool executor, the router, the human approval step, the change
executor, the verifier, and escalation.

---

## Part 2: Words you need to know

**Network**: computers and devices that send messages to each other.

**Switch**: a box that connects computers in one building or room. Picture a mail
sorting desk that delivers letters to the right desk inside one office.

**Router**: a box that connects different networks. Picture the post office that
sends letters between cities.

**IP address**: a computer's postal address, for example `10.10.10.11`.

**Subnet**: a group of IP addresses that can talk directly to each other, like all
addresses on one street. `10.10.10.x` is one street; `10.20.20.x` is another.

**VLAN (Virtual LAN)**: a way to split one physical switch into separate
"virtual" groups. Picture one office building with rooms marked "Sales" (VLAN 10)
and "Servers" (VLAN 20). People in the same room can talk freely. To leave the
room, they need a receptionist who routes them.

**Access port**: a switch socket for one computer. It belongs to one VLAN. Like a
desk assigned to one department.

**Trunk port**: a switch socket that carries many VLANs over one cable. Like a
hallway that carries mail for every department. The trunk has an **allowed list**:
only the VLANs on that list may travel down the hallway. If a VLAN is missing from
the list, its mail gets stopped at the door.

**Router-on-a-stick**: one router cable that carries all VLANs. The router has one
logical "door" (called a **subinterface**) per VLAN. Each door has the
**default gateway**, the address hosts send messages to when they need another VLAN.

**Default gateway**: the router door a computer uses to leave its own VLAN. Like
the building's reception desk.

**Encapsulation (dot1Q)**: a label stuck on each mail envelope that says which VLAN
it belongs to. The router door must read the same label as the switch sends.

**Shutdown / no shutdown**: `shutdown` turns a port off (like locking a door).
`no shutdown` turns it back on.

**Ping**: a test message that asks "are you there?" and waits for an answer.
`!!!!!` means every answer came back. `.....` means nothing came back.

**Tool**: a function the AI can call to look at something, like asking a receptionist
to read the directory. Here, tools read the simulated network.

**Tool call**: when the AI says "please run this tool with these inputs."

**Observation**: the result the tool gives back.

**tool_call_id**: a unique number on each tool call, like a receipt number. Every
piece of evidence in the report must show the receipt number of the tool result it
came from, so anyone can check it.

**Evidence**: a fact from a tool result, with its receipt number.

**Root cause**: the real reason the problem happens.

**Change request**: a written proposal of one fix, for example "add VLAN 20 to the
trunk on SW1." It is a *proposal only*. Nothing changes until a human says yes.

**Human-in-the-loop**: the app stops and asks a person before doing something
important. Like a bank asking you to confirm a large transfer.

**Simulator**: a pretend network stored as a JSON file. Changes happen here, never
on real equipment.

**JSON**: a plain text format for data, using `{ }` for groups and `[ ]` for lists.
Example: `{"vlan": 10}`. Open any `.json` file in a text editor to read it.

**Pydantic**: a library that checks data has the right shape before using it. Like a
form that refuses an address with no street name.

**LangChain**: a library that makes it easier to talk to AI models and connect
pieces together.

**Runnable**: a LangChain word for "a step you can run." It has `.invoke()` to run
it with an input and get an output. Each agent here is a Runnable, so you can
run one on its own.

**LangGraph**: a library that draws the workflow as a map of boxes (nodes) and
arrows (edges), and remembers where you are on the map.

**Node**: one box in the workflow map (one step).

**Edge**: an arrow between boxes. A **conditional edge** is an arrow chosen by a
rule, like "if approved, go left; if not, go right."

**State**: the shared case folder that travels through the map. Every node reads it
and adds pages to it.

**Reducer**: a rule for how new pages are added to the folder. "Append to the
list" (keep everything) or "replace" (overwrite the old value).

**Interrupt**: LangGraph's way of pausing the map in the middle, so a human can
answer, and then continuing from exactly the same spot.

**Checkpoint**: a saved snapshot of the case folder at each step. Saved in a
database, so it survives if the program is closed.

**SQLite**: a small database stored in one file (`checkpoints/...sqlite`). No server
needed.

**thread_id**: the label that links all snapshots for one incident. We use the
incident ID (for example `INC-1001`) so two incidents never mix.

**Hash (SHA-256)**: a fingerprint of data. If even one letter changes, the
fingerprint changes completely. We use it so an approval for one exact change
cannot be used for a different change. Like a wax seal on an envelope.

**Idempotency key**: a unique label for a change. If the same change arrives twice,
the second one is refused. Like a bank that will not process the same cheque twice.

**Guardrail**: a safety rule enforced by code, not by the AI. The AI can make
mistakes; the guardrail catches them.

**Budget (tool budget)**: a limit on how many tool calls the Researcher may make.
Like a phone-call budget on a prepaid plan.

**Escalation**: handing the problem to a senior human when the app cannot solve it.

**TF-IDF**: a simple way to search text. It gives higher scores to rare, meaningful
words ("trunk") than to common ones ("the"). Used by our knowledge search.

**Trace**: a diary of everything that happened, one line per step. Used to
understand or debug a run.

**Score / threshold**: the Critic gives a number from 0 to 100. The threshold
(85) is the pass mark.

**Pytest**: a tool that runs the tests (automatic checks that the code behaves as
promised).

**Mock / fake LLM**: a stand-in for the real AI that gives scripted answers. It lets
the tests run for free and without internet.

---

## Part 3: The full flow, step by step

Follow INC-1001 from start to finish.

```
 START
   |
   v
[1] INTAKE ------------------ copy the scenario into a private working copy
   |
   v
[2] RESEARCHER <-----------+
   |   (asks for tools)    |
   v                       |
[3] TOOL EXECUTOR ---------+   runs the tools, checks budget and inputs,
   |                            returns results with receipt numbers
   | (submits report)
   v
[4] CRITIC ----------------- scores the report (0-100)
   |
   +-- rejected, attempts left ---> back to [2] with feedback
   +-- rejected, no attempts left -> [ESCALATE] -> [SUMMARIZER]
   |
   | approved AND a change is proposed
   v
[5] HUMAN APPROVAL  (PAUSE: the app shows the exact change and asks y/n)
   |
   +-- n ----------------------> [SUMMARIZER]  status PENDING
   |
   | y
   v
[6] EXECUTOR --------------- applies that exact change to the simulator
   |                         (refuses if hash differs or already applied)
   v
[7] VERIFIER --------------- re-runs the trunk and router checks and every ping
   |
   v
[8] SUMMARIZER ------------- writes the final report and the status
   |
   v
 END
```

### What happens in INC-1001 (the example)

1. **Intake.** The app copies `inc1001_scenario.json` to `data/runtime/`, so the
   original scenario is never changed.
2. **Researcher plans.** It writes a short plan ("check inventory, test ping, check
   router, check switch, read docs, propose fix").
3. **Researcher calls tools.** For example: get the device list, ping an employee
   from an app server, ask the router for its doors, ask the switch for its trunk.
   Each answer gets a receipt number, such as `call_3`.
4. **Researcher writes a report** that cites receipt numbers for each claim.
5. **Critic reviews.** It checks each claim against the real tool results. Its
   first review is strict and may ask for more evidence (for example, router
   details), so the Researcher goes back and collects it. This is the
   "rejection and revision" you will see in traces.
6. **Critic approves** (score 85 or higher, no critical problems).
7. **Human approval.** The app shows the exact change:
   "On SW1, interface Gi1/0/24, add VLAN 20 to the allowed list, keep VLAN 10."
   You type `y` or `n`.
8. **Executor applies it** to the simulator file only, and records a "before" and
   "after" copy.
9. **Verifier re-tests** every pair of devices. All must pass.
10. **Summarizer writes the report.** The status is `RESOLVED (SIMULATED)` only if
    every verification check passed.

### Why the fix is "add", not "replace"

The trunk's allowed list currently says `[10]`. The correct fix is to **add** 20,
giving `[10, 20]`. If we replaced the list with `[20]`, employees would lose
access to VLAN 10. The app refuses any trunk change that does not preserve existing
VLANs.

---

## Part 4: Every file explained

### Top level

| File | What it does | Analogy |
|---|---|---|
| `main.py` | The terminal commands: `run`, `resume`, `show-state`, `list-threads`. Shows the approval prompt. | The front desk and the intercom |
| `demo_offline.py` | Runs four scenarios with the scripted fake AI, so you can see the workflow without a key. | A rehearsal with stand-in actors |
| `.env.example` | Template for settings. Copy it to `.env` and add your key. | A form with blanks to fill in |
| `.env` | (You create this.) Your real key and settings. Never shared. | Your house key |
| `.gitignore` | Tells version control to ignore secrets and runtime files. | A "do not copy" sticker |
| `requirements.txt` | The exact library versions that were tested. | A shopping list with brand names |
| `README.md` | Exact setup and run commands. | The instruction manual |
| `LEARN.md` | This file. | The textbook |
| `ACCEPTANCE_CHECKLIST.md` | Each requirement and the test or file that proves it. | A tick-list for an inspector |

### data/

| Path | What it does |
|---|---|
| `data/scenarios/inc1001_scenario.json` | The simulated network for INC-1001. **The fault is here**, and only here. |
| `data/scenarios/inc1002_scenario.json` | A different fault: a router door is shut. |
| `data/scenarios/inc1003_scenario.json` | Two faults: the trunk, plus a wrong gateway on the servers. The trunk fix alone does not fix it. |
| `data/knowledge_base/*.md` | Generic troubleshooting notes (like a company's internal wiki). They never say what the fault is. |
| `data/runtime/` | Working copies created each run. Safe to delete. |

### src/ (the core code)

| File | What it does | Analogy |
|---|---|---|
| `src/config.py` | Reads settings from `.env` and defaults. Does not store the key. | The settings panel |
| `src/simulator.py` | Pretends to be the network. Answers "what does the switch show?" and "does this ping work?" by checking current data. Writes changes only when approved. | A dollhouse model of the office |
| `src/knowledge.py` | Searches the docs and returns the matching sections with file names. | A librarian who finds pages by keywords |
| `src/schemas.py` | The fill-in forms the AI must use: research report, plan, critic review, summary. | Order slips with fixed boxes |
| `src/state.py` | Defines the shared case folder and how each part is updated. | The file folder that moves between desks |
| `src/guardrails.py` | Code-based checks: every citation is real, the checklist is covered, the approval rule, the status decision. | The teacher who checks the student's answers against the textbook |
| `src/tracing.py` | Prints the colourful progress panels, and writes the trace file. Hides anything that looks like a key. | The black box in an aeroplane, plus the cabin announcements |
| `src/llm.py` | Creates the OpenAI connection. Reads the key from the environment. | Hiring the expert |
| `src/graph.py` | Draws the workflow map: which node connects to which. | The route map |

### src/agents/

| File | What it does |
|---|---|
| `prompts.py` | The instructions given to each AI agent. They describe the method and rules, and **never** the answer. |
| `researcher.py` | The detective. Each step, it either asks for tools or submits a report. |
| `critic.py` | The editor. The AI gives a score; then code decides approval (score at least 85 AND no critical issues). Overrides the AI if it disagrees. |
| `summarizer.py` | The clerk. Writes the final report. The status comes from code; if the AI's text claims "resolved" when the facts do not support it, the text is replaced. |

### src/nodes/ (plain code, no AI)

| File | What it does |
|---|---|
| `intake.py` | Starts a new incident and makes its private network copy. |
| `tool_executor.py` | Runs the tools the Researcher asked for, after checking they are allowed, within budget, and have valid inputs. |
| `router.py` | The signposts. Looks at the case folder and says which node is next. |
| `approval.py` | Pauses the workflow and asks the human. Records the answer and the fingerprint of the change. |
| `executor.py` | Applies the approved change. Refuses if there is no approval, the fingerprint differs, or it was already applied. |
| `verifier.py` | Re-tests the network after the change and records each check as pass or fail. |
| `escalation.py` | Stops after too many rejections and hands the case to a senior engineer. |

### src/tools/

| File | What it does |
|---|---|
| `schemas.py` | Input checks for every tool. Rejects unknown devices, interfaces, VLANs, and extra fields. |
| `implementations.py` | What each tool actually does (read the simulator; create a proposal). |
| `registry.py` | The list of all tools, which agent may use each one, and the tool descriptions the AI sees. |
| `privileged.py` | The one tool that changes the simulator. It is **not** in the registry, so no AI can ever call it. |

### tests/

| File | What it checks |
|---|---|
| `conftest.py` | Shared test setup. Each test gets its own temporary folders. |
| `fakes.py` | The scripted fake AI used by tests. Picks tools by reading the results. |
| `test_simulator.py` | Pings and diagnostics respond to the current network state. |
| `test_tools_and_guardrails.py` | Allowed tools, input checks, budgets, citation checks. |
| `test_executor_safety.py` | Unapproved, wrong-fingerprint, and duplicate changes are blocked. |
| `test_workflow.py` | Full runs: rejection then approval, escalation, human rejection, failed verification. |
| `test_checkpoint.py` | Saved state survives a restart; two incidents stay separate. |
| `test_no_fault_leak.py` | The fault details never appear in prompts, tool text, docs, or code. |
| `test_cli.py` | The terminal commands, the approval prompt, and the default-off test flags. |

---

## Part 5: The safety rules, in plain words

1. **The AI cannot change the network directly.** The only function that can change
   it is not offered to any AI.
2. **Every change needs a yes from a human.** The approval is tied to the fingerprint
   of the exact change. Change one letter and the approval no longer counts.
3. **No duplicates.** The same change cannot be applied twice.
4. **Trunks are only extended, never replaced.** This protects VLAN 10.
5. **Every claim needs a receipt.** A report that cites a tool call that never
   happened is rejected by code.
6. **Limits on work.** Each attempt and the whole investigation have a maximum
   number of tool calls, so the AI cannot loop forever.
7. **RESOLVED needs proof.** The status is `RESOLVED (SIMULATED)` only if the change
   was approved, applied, and every verification check passed.
8. **Rejected means unchanged.** If the human says no, the network file stays
   byte-for-byte the same, and a test proves it.
9. **Secrets stay out.** The key is read by the OpenAI library from `.env`, never
   printed, and any key-like text is masked in the trace files.

---

## Part 6: How to read a trace file

Each line of `traces/INC-1001.trace.jsonl` is one event. Look for these `kind` values, in order:

| kind | Meaning |
|---|---|
| `intake` | The incident started |
| `attempt_start` | A research attempt began, with its tool budget |
| `plan` | The Researcher's plan |
| `tool_call` | A tool was requested |
| `observation` | The tool's answer (look at `id`, the receipt number) |
| `blocked` | A tool was refused (not allowed, or over budget) |
| `report` | The Researcher submitted a report |
| `critic` | The score, the decision, and the feedback |
| `approval_request` / `approval` | The human was asked, and answered |
| `execution` | The simulator change was applied (or refused) |
| `verification` | Each check, pass or fail |
| `final_report` | The final status and report |

---

## Part 7: Things to try

1. Run the tests and read a few of them. Each test name says what it proves.
2. Open `data/scenarios/inc1001_scenario.json`. Find the trunk line. Then change
   `allowed_vlans` to `[10, 20]` in a copy and watch the ping results change.
   (Do this on a copy, not the original.)
3. Run `python demo_offline.py` and open `traces/offline_demo/INC-1001.trace.jsonl`.
4. Once you have your key, run INC-1001 and type `n` at the prompt. Then run
   `python main.py show-state --incident INC-1001` and see that the status is PENDING.
