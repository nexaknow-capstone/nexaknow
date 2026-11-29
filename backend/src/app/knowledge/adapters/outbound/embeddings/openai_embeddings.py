import logging

from app.knowledge.application.ports import EmbeddingsUnavailable

logger = logging.getLogger(__name__)

# the vector column size (migration 0006). text-embedding-3-small returns
# 1536 dimensions; other text-embedding-3 models are asked for 1536 too
EMBEDDING_DIMENSIONS = 1536
# at most this many texts per request
BATCH_SIZE = 64
# the evidence threshold of docs/decisions/0022, not yet calibrated for
# OpenAI's models (docs/decisions/0028)
OPENAI_MIN_SIMILARITY = 0.30


# implements EmbeddingProvider with the OpenAI API (docs/decisions/0022).
# The key and model come from configuration; errors are reported without
# the key or the text that was sent
class OpenAIEmbeddings:
    dimensions = EMBEDDING_DIMENSIONS
    min_similarity = OPENAI_MIN_SIMILARITY

    def __init__(self, api_key: str, model: str, timeout_seconds: float = 30.0):
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=2)
        self._model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start:start + BATCH_SIZE]
            try:
                response = self._client.embeddings.create(
                    input=batch, model=self._model, dimensions=EMBEDDING_DIMENSIONS
                )
            except Exception as error:  # noqa: BLE001 - every provider error is "unavailable"
                logger.warning("embedding request failed: %s", type(error).__name__)
                raise EmbeddingsUnavailable(type(error).__name__) from None
            vectors.extend(item.embedding for item in sorted(response.data, key=lambda d: d.index))
        if any(len(v) != EMBEDDING_DIMENSIONS for v in vectors) or len(vectors) != len(texts):
            raise EmbeddingsUnavailable("unexpected embedding shape")
        return vectors

    # OpenAI embeds questions and documents the same way
    def embed_query(self, text: str) -> list[float]:
        return self.embed([text])[0]


# no provider configured: indexing waits and the Copilot says it is not
# configured
class NoEmbeddings:
    dimensions = EMBEDDING_DIMENSIONS
    min_similarity = OPENAI_MIN_SIMILARITY

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingsUnavailable("no embedding provider is configured")

    def embed_query(self, text: str) -> list[float]:
        raise EmbeddingsUnavailable("no embedding provider is configured")
