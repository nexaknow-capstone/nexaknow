from app.knowledge.adapters.outbound.embeddings.gemini_embeddings import GeminiEmbeddings
from app.knowledge.adapters.outbound.embeddings.openai_embeddings import NoEmbeddings, OpenAIEmbeddings
from app.knowledge.application.ports import EmbeddingProvider
from app.knowledge.infrastructure.config import (
    GEMINI,
    OPENAI,
    GeminiSettings,
    OpenAISettings,
    ai_provider,
    get_gemini_settings,
    get_openai_settings,
)


# the embedding settings of the configured provider (AI_PROVIDER, docs/
# decisions/0025), or None while it is not fully configured. Reads the
# environment only; no client is created
def _embedding_settings() -> OpenAISettings | GeminiSettings | None:
    provider = ai_provider()
    if provider == OPENAI:
        return get_openai_settings()
    if provider == GEMINI:
        gemini = get_gemini_settings()
        return gemini if gemini is not None and gemini.embedding_model is not None else None
    return None


# the configured provider, or one that reports "unavailable" without one
def build_embeddings() -> EmbeddingProvider:
    settings = _embedding_settings()
    if isinstance(settings, OpenAISettings):
        return OpenAIEmbeddings(settings.api_key, settings.embedding_model)
    if isinstance(settings, GeminiSettings) and settings.embedding_model is not None:
        return GeminiEmbeddings(settings.api_key, settings.embedding_model)
    return NoEmbeddings()


def embeddings_configured() -> bool:
    return _embedding_settings() is not None
