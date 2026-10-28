import os

from app.ai.adapters.outbound.llm.openai_chat import OpenAIChat
from app.ai.application.ports import ChatModel
from app.knowledge.infrastructure.config import (
    GEMINI,
    OPENAI,
    GeminiSettings,
    OpenAISettings,
    ai_provider,
    get_gemini_settings,
    get_openai_settings,
)
from app.knowledge.infrastructure.dependencies import embeddings_configured

# per-user question limit (specification §18: AI usage is always limited).
# 20 per hour is a conservative default pending a product decision
DEFAULT_QUESTIONS_PER_HOUR = 20


def questions_per_hour() -> int:
    try:
        return max(int(os.environ.get("AI_QUESTIONS_PER_HOUR", DEFAULT_QUESTIONS_PER_HOUR)), 1)
    except ValueError:
        return DEFAULT_QUESTIONS_PER_HOUR


# the chat settings of the configured provider (AI_PROVIDER, docs/decisions/
# 0025): an API key and an explicit chat model, or None, and the Copilot
# reports "not configured" instead of guessing. Reads the environment only
def _chat_settings() -> OpenAISettings | GeminiSettings | None:
    provider = ai_provider()
    settings: OpenAISettings | GeminiSettings | None = None
    if provider == OPENAI:
        settings = get_openai_settings()
    elif provider == GEMINI:
        settings = get_gemini_settings()
    return settings if settings is not None and settings.chat_model is not None else None


# questions also need embeddings, so both must be configured
def copilot_configured() -> bool:
    return _chat_settings() is not None and embeddings_configured()


def build_chat_model() -> ChatModel | None:
    settings = _chat_settings()
    if isinstance(settings, OpenAISettings) and settings.chat_model is not None:
        return OpenAIChat(settings.api_key, settings.chat_model)
    if isinstance(settings, GeminiSettings) and settings.chat_model is not None:
        return OpenAIChat.for_gemini(settings.api_key, settings.chat_model, settings.reasoning_effort)
    return None
