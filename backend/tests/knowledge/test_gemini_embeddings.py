import json
import logging
import math

import httpx
import pytest

from app.knowledge.adapters.outbound.embeddings.gemini_embeddings import (
    BATCH_SIZE,
    GeminiEmbeddings,
)
from app.knowledge.application.ports import EmbeddingsUnavailable

# the Gemini embeddings adapter (docs/decisions/0025) against a fake HTTP
# transport: no request ever leaves the machine. SECRET stands in for a key
# and must never appear in logs or errors

SECRET = "test-key-not-real"
URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-2:batchEmbedContents"


def vector(scale: float = 2.0) -> list[float]:
    return [scale] * 1536


class Google:
    """Answers like batchEmbedContents and records every request."""

    def __init__(self, respond=None):
        self.requests: list[httpx.Request] = []
        self.respond = respond or self.ok

    @staticmethod
    def ok(request: httpx.Request) -> httpx.Response:
        count = len(json.loads(request.content)["requests"])
        return httpx.Response(200, json={"embeddings": [{"values": vector()} for _ in range(count)]})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.respond(request)

    def bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]


def adapter(google: Google, model: str = "gemini-embedding-2") -> GeminiEmbeddings:
    return GeminiEmbeddings(SECRET, model, transport=httpx.MockTransport(google))


def answering(status: int = 200, body=None, raw: bytes | None = None) -> Google:
    def respond(request):
        if raw is not None:
            return httpx.Response(status, content=raw)
        return httpx.Response(status, json=body)
    return Google(respond)


# request format


def test_documents_are_sent_one_content_each_with_the_document_prefix():
    google = Google()

    adapter(google).embed(["Travel budget is 5000 euros", "Hotels up to 200"])

    [request] = google.requests
    assert str(request.url) == URL
    assert request.method == "POST"
    assert request.headers["x-goog-api-key"] == SECRET
    assert google.bodies()[0] == {
        "requests": [
            {
                "model": "models/gemini-embedding-2",
                "content": {"parts": [{"text": "title: none | text: Travel budget is 5000 euros"}]},
                "output_dimensionality": 1536,
            },
            {
                "model": "models/gemini-embedding-2",
                "content": {"parts": [{"text": "title: none | text: Hotels up to 200"}]},
                "output_dimensionality": 1536,
            },
        ]
    }


def test_a_question_is_sent_with_the_query_prefix_and_the_same_model_and_size():
    google = Google()

    adapter(google).embed_query("What is the travel budget?")

    [item] = google.bodies()[0]["requests"]
    assert item == {
        "model": "models/gemini-embedding-2",
        "content": {"parts": [{"text": "task: search result | query: What is the travel budget?"}]},
        "output_dimensionality": 1536,
    }


def test_large_inputs_are_split_into_batches_and_keep_their_order():
    def respond(request):
        texts = [r["content"]["parts"][0]["text"] for r in json.loads(request.content)["requests"]]
        # each vector's scale encodes its text's number, to check the order
        return httpx.Response(200, json={"embeddings": [
            {"values": [float(t.rsplit(" ", 1)[1]) + 1] + [0.0] * 1535} for t in texts
        ]})
    google = Google(respond)

    vectors = adapter(google).embed([f"chunk {n}" for n in range(BATCH_SIZE + 3)])

    assert [len(json.loads(r.content)["requests"]) for r in google.requests] == [BATCH_SIZE, 3]
    assert len(vectors) == BATCH_SIZE + 3
    assert all(v[0] == 1.0 for v in vectors)  # each normalized to length 1


def test_no_request_is_made_for_no_texts():
    google = Google()

    assert adapter(google).embed([]) == []
    assert google.requests == []


@pytest.mark.parametrize("model", ["", "../other", "gemini-embedding-2?x=1", "models/gemini-embedding-2", "A B"])
def test_only_plain_model_ids_can_reach_the_url(model):
    with pytest.raises(ValueError):
        GeminiEmbeddings(SECRET, model)


# vector validation and normalization


def test_vectors_are_normalized_to_length_one():
    [values] = adapter(Google()).embed(["text"])

    assert len(values) == 1536
    assert math.isclose(math.sqrt(sum(v * v for v in values)), 1.0, rel_tol=1e-9)
    assert math.isclose(values[0], 1 / math.sqrt(1536), rel_tol=1e-9)


@pytest.mark.parametrize(
    ("values", "code"),
    [
        ([0.1] * 3072, "unexpected_dimensions"),  # never truncated
        ([0.1] * 1535, "unexpected_dimensions"),  # never padded
        ([], "unexpected_dimensions"),
        (None, "unexpected_dimensions"),
        ("0.1,0.2", "unexpected_dimensions"),
        ([0.0] * 1536, "zero_vector"),
        ([float("nan")] + [0.1] * 1535, "invalid_values"),
        ([float("inf")] + [0.1] * 1535, "invalid_values"),
        (["0.1"] + [0.1] * 1535, "invalid_values"),
        ([True] + [0.1] * 1535, "invalid_values"),
        ([None] + [0.1] * 1535, "invalid_values"),
    ],
)
def test_invalid_vectors_fail_the_whole_request(values, code):
    # raw JSON, since a server may send the NaN and Infinity literals that
    # Python's JSON parser accepts
    body = json.dumps({"embeddings": [{"values": vector()}, {"values": values}]}, allow_nan=True)
    google = answering(raw=body.encode())

    with pytest.raises(EmbeddingsUnavailable) as raised:
        adapter(google).embed(["first", "second"])

    assert str(raised.value) == code


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"embeddings": None},
        {"embeddings": [{"values": vector()}]},  # one vector for two texts
        {"embeddings": [{"values": vector()}] * 3},  # three for two
        {"embeddings": [{"values": vector()}, "not an object"]},
        {"embedding": {"values": vector()}},  # embedContent's shape, not the batch's
        [],
    ],
)
def test_a_malformed_response_is_rejected(body):
    with pytest.raises(EmbeddingsUnavailable, match="malformed_response"):
        adapter(answering(body=body)).embed(["first", "second"])


def test_a_response_that_is_not_json_is_rejected():
    with pytest.raises(EmbeddingsUnavailable, match="malformed_response"):
        adapter(answering(raw=b"<html>error</html>")).embed(["text"])


# provider errors


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "bad_request"),
        (401, "not_authorized"),
        (403, "not_authorized"),
        (429, "rate_limited"),
        (500, "upstream_error"),
        (503, "upstream_error"),
        (302, "unexpected_status_302"),  # redirects are never followed
        (404, "unexpected_status_404"),
    ],
)
def test_http_errors_become_unavailable_with_a_fixed_code(status, code):
    google = answering(status=status, body={"error": {"message": "details"}})

    with pytest.raises(EmbeddingsUnavailable) as raised:
        adapter(google).embed(["text"])

    assert str(raised.value) == code
    assert len(google.requests) == 1  # no retry loop inside the adapter


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (httpx.ReadTimeout("slow"), "timeout"),
        (httpx.ConnectTimeout("slow"), "timeout"),
        (httpx.ConnectError("down"), "network_error"),
    ],
)
def test_timeouts_and_network_failures_become_unavailable(error, code):
    def respond(request):
        raise error

    with pytest.raises(EmbeddingsUnavailable) as raised:
        adapter(Google(respond)).embed_query("question")

    assert str(raised.value) == code


# secrets and content stay out of logs and errors


def test_the_key_and_the_text_never_reach_logs_or_errors(caplog):
    caplog.set_level(logging.DEBUG)
    text = "CONFIDENTIAL-SYNTHETIC-MARKER"

    for status in (400, 401, 429, 500):
        with pytest.raises(EmbeddingsUnavailable) as raised:
            adapter(answering(status=status, body={"error": {"message": SECRET}})).embed([text])
        assert SECRET not in str(raised.value) and text not in str(raised.value)

    logged = caplog.text
    assert "gemini embedding request failed" in logged
    assert SECRET not in logged
    assert text not in logged
    assert "x-goog-api-key" not in logged
