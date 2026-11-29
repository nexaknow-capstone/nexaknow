import logging
import math
import re

import httpx

from app.knowledge.adapters.outbound.embeddings.openai_embeddings import EMBEDDING_DIMENSIONS
from app.knowledge.application.ports import EmbeddingsUnavailable

logger = logging.getLogger(__name__)

# Google's native Gemini API (docs/decisions/0025). Fixed here, so the key
# can only ever be sent to Google
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta"
# texts per batchEmbedContents request; Google documents no limit, so this
# stays conservative
BATCH_SIZE = 50
# gemini-embedding-2 takes the retrieval task as a text prefix instead of a
# taskType field (Google's embeddings guide, asymmetric retrieval). No title
# is sent, so a file name never leaves with the text
DOCUMENT_PREFIX = "title: none | text: "
QUERY_PREFIX = "task: search result | query: "
# a model id is part of the URL path, so only plain ids are accepted; the
# settings use the same rule, so an invalid id is "not configured" there
MODEL_ID = re.compile(r"[a-z0-9][a-z0-9.\-]*")


def _unavailable(code: str) -> EmbeddingsUnavailable:
    logger.warning("gemini embedding request failed: %s", code)
    return EmbeddingsUnavailable(code)


def _status_code(status: int) -> str:
    if status == 400:
        return "bad_request"
    if status in (401, 403):
        return "not_authorized"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "upstream_error"
    return f"unexpected_status_{status}"


# a vector is used only if it has exactly the column's size and only finite
# numbers; it is then scaled to length 1. Nothing is ever truncated, padded
# or made up: anything else fails the whole request
def _checked(values: object) -> list[float]:
    if not isinstance(values, list) or len(values) != EMBEDDING_DIMENSIONS:
        raise _unavailable("unexpected_dimensions")
    if not all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values
    ):
        raise _unavailable("invalid_values")
    norm = math.sqrt(math.fsum(v * v for v in values))
    if norm == 0 or not math.isfinite(norm):
        raise _unavailable("zero_vector")
    return [v / norm for v in values]


# implements EmbeddingProvider with Gemini's native batchEmbedContents
# endpoint. Each text is its own Content (several parts in one Content would
# be blended into a single embedding), with output_dimensionality set to the
# vector column's size. Errors are reported as fixed codes, never with the
# key, the request or the text
class GeminiEmbeddings:
    dimensions = EMBEDDING_DIMENSIONS
    # provisional (docs/decisions/0028): calibrated for gemini-embedding-2 on
    # a small synthetic set (24 questions, 3 documents), where unrelated
    # questions scored up to 0.64 and the weakest relevant fact 0.66. To be
    # reassessed with a broader evaluation set
    min_similarity = 0.60

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ):
        if not MODEL_ID.fullmatch(model):
            raise ValueError("invalid Gemini embedding model id")
        self._model = model
        self._client = httpx.Client(
            base_url=GEMINI_API_URL,
            headers={"x-goog-api-key": api_key},
            timeout=timeout_seconds,
            follow_redirects=False,
            transport=transport,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._embed([DOCUMENT_PREFIX + text for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([QUERY_PREFIX + text])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors.extend(self._batch(texts[start:start + BATCH_SIZE]))
        return vectors

    def _batch(self, texts: list[str]) -> list[list[float]]:
        model = f"models/{self._model}"
        body = {
            "requests": [
                {
                    "model": model,
                    "content": {"parts": [{"text": text}]},
                    "output_dimensionality": EMBEDDING_DIMENSIONS,
                }
                for text in texts
            ]
        }
        try:
            response = self._client.post(f"/{model}:batchEmbedContents", json=body)
        except httpx.TimeoutException:
            raise _unavailable("timeout") from None
        except httpx.HTTPError:
            raise _unavailable("network_error") from None
        if response.status_code != 200:
            raise _unavailable(_status_code(response.status_code))
        try:
            data = response.json()
        except ValueError:
            raise _unavailable("malformed_response") from None
        embeddings = data.get("embeddings") if isinstance(data, dict) else None
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise _unavailable("malformed_response")
        if not all(isinstance(e, dict) for e in embeddings):
            raise _unavailable("malformed_response")
        return [_checked(e.get("values")) for e in embeddings]
