import os
from dataclasses import dataclass

from app.shared.infrastructure.config import load_environment

load_environment()

# docs/decisions/0022: OpenAI is the initial provider, configured only
# through the environment. Values are never logged or returned by the API
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"


@dataclass(frozen=True)
class OpenAISettings:
    api_key: str
    embedding_model: str
    # None until configured: the Copilot then reports "not configured"
    chat_model: str | None


def get_openai_settings() -> OpenAISettings | None:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None
    return OpenAISettings(
        api_key=api_key,
        embedding_model=os.environ.get("OPENAI_EMBEDDING_MODEL", "").strip() or DEFAULT_EMBEDDING_MODEL,
        chat_model=os.environ.get("OPENAI_CHAT_MODEL", "").strip() or None,
    )


# the background indexer is off unless enabled (tests keep it off)
def indexing_enabled() -> bool:
    return os.environ.get("KNOWLEDGE_INDEXING_ENABLED", "").strip().lower() == "true"


def indexing_interval_seconds() -> float:
    try:
        return max(float(os.environ.get("KNOWLEDGE_INDEXING_INTERVAL_SECONDS", "60")), 5.0)
    except ValueError:
        return 60.0
