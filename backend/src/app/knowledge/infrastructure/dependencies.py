from app.knowledge.adapters.outbound.embeddings.openai_embeddings import NoEmbeddings, OpenAIEmbeddings
from app.knowledge.application.ports import EmbeddingProvider
from app.knowledge.infrastructure.config import get_openai_settings


# the configured provider, or one that reports "unavailable" without a key
def build_embeddings() -> EmbeddingProvider:
    settings = get_openai_settings()
    if settings is None:
        return NoEmbeddings()
    return OpenAIEmbeddings(settings.api_key, settings.embedding_model)


def embeddings_configured() -> bool:
    return get_openai_settings() is not None
