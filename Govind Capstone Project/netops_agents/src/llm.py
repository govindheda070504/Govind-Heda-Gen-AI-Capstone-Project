"""Create the OpenAI chat model used by the agents.

ChatOpenAI reads OPENAI_API_KEY from the environment by itself, so the
key never passes through our code, settings, or logs.
"""

from __future__ import annotations

from langchain_openai import ChatOpenAI

from src.config import Settings, openai_key_present


def make_chat_model(settings: Settings) -> ChatOpenAI:
    if not openai_key_present():
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to the .env file.")
    kwargs = {"model": settings.openai_model, "max_retries": 3, "timeout": 120}
    if settings.openai_temperature is not None:
        kwargs["temperature"] = settings.openai_temperature
    return ChatOpenAI(**kwargs)
