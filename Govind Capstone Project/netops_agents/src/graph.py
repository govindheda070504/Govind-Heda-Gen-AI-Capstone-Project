"""The LangGraph workflow: which node runs after which.

    START -> intake -> researcher <-> tool_executor
                         |
                         v
                       critic --(rejected, attempts left)--> researcher
                         |  \\--(rejected, no attempts left)--> escalate -> summarizer
                         v
                  human_approval (PAUSE) --(rejected)--> summarizer
                         v
                      executor --(refused)--> summarizer
                         v
                      verifier -> summarizer -> END

Analogy: the route map of a post office. Each parcel (incident) follows
the arrows; at some crossings a signpost (router function) picks the way.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Callable

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from src.agents.critic import build_critic
from src.agents.researcher import build_researcher
from src.agents.summarizer import build_summarizer
from src.config import Settings
from src.nodes import router
from src.nodes.approval import build_human_approval
from src.nodes.escalation import build_escalation
from src.nodes.executor import build_executor
from src.nodes.intake import build_intake
from src.nodes.tool_executor import build_tool_executor
from src.nodes.verifier import build_verifier
from src.state import IncidentState


def open_checkpointer(db_path: Path) -> SqliteSaver:
    """A durable SQLite checkpointer: every step of every incident is saved to disk."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    return SqliteSaver(conn)


def build_graph(
    settings: Settings,
    researcher_llm: Any,
    critic_llm: Any | None = None,
    summarizer_llm: Any | None = None,
    checkpointer: Any = None,
    emit: Callable[..., None] | None = None,
):
    emit = emit or (lambda *a, **k: None)
    graph = StateGraph(IncidentState)

    graph.add_node("intake", build_intake(settings, emit))
    graph.add_node("researcher", build_researcher(researcher_llm, settings, emit))
    graph.add_node("tool_executor", build_tool_executor(settings, emit))
    graph.add_node("critic", build_critic(critic_llm or researcher_llm, settings, emit))
    graph.add_node("escalate", build_escalation(emit))
    graph.add_node("human_approval", build_human_approval(emit))
    graph.add_node("executor", build_executor(emit))
    graph.add_node("verifier", build_verifier(settings, emit))
    graph.add_node("summarizer", build_summarizer(summarizer_llm or researcher_llm, settings, emit))

    graph.add_edge(START, "intake")
    graph.add_edge("intake", "researcher")
    graph.add_conditional_edges("researcher", router.after_researcher, ["tool_executor", "critic", "researcher"])
    graph.add_edge("tool_executor", "researcher")
    graph.add_conditional_edges("critic", router.after_critic, ["human_approval", "summarizer", "escalate", "researcher"])
    graph.add_edge("escalate", "summarizer")
    graph.add_conditional_edges("human_approval", router.after_approval, ["executor", "summarizer"])
    graph.add_conditional_edges("executor", router.after_executor, ["verifier", "summarizer"])
    graph.add_edge("verifier", "summarizer")
    graph.add_edge("summarizer", END)

    return graph.compile(checkpointer=checkpointer)


def thread_config(incident_id: str, recursion_limit: int = 150) -> dict:
    """thread_id = incident ID, so each incident has its own saved history."""
    return {"configurable": {"thread_id": incident_id}, "recursion_limit": recursion_limit}
