import logging
import os
from dataclasses import dataclass, field

from app.knowledge.adapters.outbound.embeddings.gemini_embeddings import MODEL_ID
from app.shared.infrastructure.config import load_environment

load_environment()

logger = logging.getLogger(__name__)

# docs/decisions/0022 and 0025: the AI provider is chosen and configured only
# through the environment. OpenAI is the default; Gemini is explicit
# (AI_PROVIDER=gemini). Values are never logged or returned by the API
OPENAI = "openai"
GEMINI = "gemini"
PROVIDERS = (OPENAI, GEMINI)
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
# Gemini 3 models always think; "minimal" keeps that small so the answer
# fits the Copilot's output limit (values accepted by Google's
# OpenAI-compatible endpoint)
REASONING_EFFORTS = ("minimal", "low", "medium", "high")
DEFAULT_GEMINI_REASONING_EFFORT = "minimal"


@dataclass(frozen=True)
class OpenAISettings:
    api_key: str = field(repr=False)
    embedding_model: str
    # None until configured: the Copilot then reports "not configured"
    chat_model: str | None


@dataclass(frozen=True)
class GeminiSettings:
    api_key: str = field(repr=False)
    # both models must be named; there are no defaults for Gemini, so a
    # missing one reports "not configured" instead of guessing
    embedding_model: str | None
    chat_model: str | None
    reasoning_effort: str


def _setting(name: str) -> str:
    return os.environ.get(name, "").strip()


# "openai" when unset; None for an unknown value, which leaves both the
# indexer and the Copilot unconfigured rather than guessing a provider
def ai_provider() -> str | None:
    provider = _setting("AI_PROVIDER").lower() or OPENAI
    if provider not in PROVIDERS:
        logger.warning("AI_PROVIDER is not one of %s; AI features stay off", ", ".join(PROVIDERS))
        return None
    return provider


def get_openai_settings() -> OpenAISettings | None:
    api_key = _setting("OPENAI_API_KEY")
    if not api_key:
        return None
    return OpenAISettings(
        api_key=api_key,
        embedding_model=_setting("OPENAI_EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL,
        chat_model=_setting("OPENAI_CHAT_MODEL") or None,
    )


def get_gemini_settings() -> GeminiSettings | None:
    api_key = _setting("GEMINI_API_KEY")
    if not api_key:
        return None
    effort = _setting("GEMINI_REASONING_EFFORT").lower() or DEFAULT_GEMINI_REASONING_EFFORT
    if effort not in REASONING_EFFORTS:
        logger.warning("GEMINI_REASONING_EFFORT is not one of %s; Gemini stays off", ", ".join(REASONING_EFFORTS))
        return None
    # the embedding model id goes into the request URL; an id the adapter
    # would refuse (such as "models/gemini-embedding-2") is a configuration
    # error, so Gemini stays off instead of failing on every question
    embedding_model = _setting("GEMINI_EMBEDDING_MODEL") or None
    if embedding_model is not None and not MODEL_ID.fullmatch(embedding_model):
        logger.warning("GEMINI_EMBEDDING_MODEL is not a plain model id; Gemini stays off")
        return None
    return GeminiSettings(
        api_key=api_key,
        embedding_model=embedding_model,
        chat_model=_setting("GEMINI_CHAT_MODEL") or None,
        reasoning_effort=effort,
    )


# the background indexer is off unless enabled (tests keep it off)
def indexing_enabled() -> bool:
    return os.environ.get("KNOWLEDGE_INDEXING_ENABLED", "").strip().lower() == "true"


def indexing_interval_seconds() -> float:
    try:
        return max(float(os.environ.get("KNOWLEDGE_INDEXING_INTERVAL_SECONDS", "60")), 5.0)
    except ValueError:
        return 60.0
