import os

from app.ai.adapters.outbound.llm.openai_chat import OpenAIChat
from app.ai.application.ports import ChatModel
from app.knowledge.infrastructure.config import get_openai_settings

# per-user question limit (specification §18: AI usage is always limited).
# 20 per hour is a conservative default pending a product decision
DEFAULT_QUESTIONS_PER_HOUR = 20


def questions_per_hour() -> int:
    try:
        return max(int(os.environ.get("AI_QUESTIONS_PER_HOUR", DEFAULT_QUESTIONS_PER_HOUR)), 1)
    except ValueError:
        return DEFAULT_QUESTIONS_PER_HOUR


# the Copilot needs both an API key and an explicit chat model; without
# either it reports "not configured" instead of guessing a model
def copilot_configured() -> bool:
    settings = get_openai_settings()
    return settings is not None and settings.chat_model is not None


def build_chat_model() -> ChatModel | None:
    settings = get_openai_settings()
    if settings is None or settings.chat_model is None:
        return None
    return OpenAIChat(settings.api_key, settings.chat_model)
