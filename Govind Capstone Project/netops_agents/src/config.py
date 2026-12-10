"""Application settings.

All tunable numbers live here. Values come from environment variables
(or the .env file), with safe defaults. The OpenAI API key is NOT stored
in this object: the OpenAI client reads it straight from the environment,
so it can never be printed by accident.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# The project folder (the one that contains main.py).
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _path(name: str, default: str) -> Path:
    raw = os.getenv(name, "").strip() or default
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _budgets(raw: str) -> list[int]:
    return [int(part) for part in raw.split(",") if part.strip()]


@dataclass
class Settings:
    openai_model: str = "gpt-5.4-mini"
    openai_temperature: float | None = None
    approval_threshold: int = 85
    max_research_attempts: int = 3
    # Tool budget for each research attempt (attempt 1 is index 0).
    attempt_tool_budgets: list[int] = field(default_factory=lambda: [3, 12, 12])
    max_tool_calls_per_attempt: int = 12
    max_tool_calls_total: int = 30
    max_researcher_turns_per_attempt: int = 15
    scenario_file: Path = PROJECT_ROOT / "data/scenarios/inc1001_scenario.json"
    checkpoint_db: Path = PROJECT_ROOT / "checkpoints/netops_checkpoints.sqlite"
    runtime_dir: Path = PROJECT_ROOT / "data/runtime"
    trace_dir: Path = PROJECT_ROOT / "traces"
    knowledge_dir: Path = PROJECT_ROOT / "data/knowledge_base"

    def tool_budget_for_attempt(self, attempt: int) -> int:
        """How many network tool calls the Researcher may make in this attempt."""
        index = attempt - 1
        if 0 <= index < len(self.attempt_tool_budgets):
            return self.attempt_tool_budgets[index]
        return self.max_tool_calls_per_attempt


def load_settings(env_file: Path | None = None) -> Settings:
    """Read settings from .env / environment variables."""
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
    temperature = os.getenv("OPENAI_TEMPERATURE", "").strip()
    return Settings(
        openai_model=os.getenv("OPENAI_MODEL", "").strip() or "gpt-5.4-mini",
        openai_temperature=float(temperature) if temperature else None,
        approval_threshold=_int("APPROVAL_THRESHOLD", 85),
        max_research_attempts=_int("MAX_RESEARCH_ATTEMPTS", 3),
        attempt_tool_budgets=_budgets(os.getenv("ATTEMPT_TOOL_BUDGETS", "3,12,12")),
        max_tool_calls_per_attempt=_int("MAX_TOOL_CALLS_PER_ATTEMPT", 12),
        max_tool_calls_total=_int("MAX_TOOL_CALLS_TOTAL", 30),
        max_researcher_turns_per_attempt=_int("MAX_RESEARCHER_TURNS_PER_ATTEMPT", 15),
        scenario_file=_path("SCENARIO", "data/scenarios/inc1001_scenario.json"),
        checkpoint_db=_path("CHECKPOINT_DB", "checkpoints/netops_checkpoints.sqlite"),
        runtime_dir=_path("RUNTIME_DIR", "data/runtime"),
        trace_dir=_path("TRACE_DIR", "traces"),
        knowledge_dir=_path("KNOWLEDGE_DIR", "data/knowledge_base"),
    )


def openai_key_present() -> bool:
    """True if a key is set. We only check that it exists; we never read it out."""
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return bool(key) and key != "sk-your-key-here"
