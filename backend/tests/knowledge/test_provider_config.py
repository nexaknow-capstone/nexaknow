import pytest

from app.ai.adapters.outbound.llm.openai_chat import GEMINI_OPENAI_BASE_URL, OpenAIChat
from app.ai.infrastructure.dependencies import build_chat_model, copilot_configured
from app.knowledge.adapters.outbound.embeddings.gemini_embeddings import GeminiEmbeddings
from app.knowledge.adapters.outbound.embeddings.openai_embeddings import (
    NoEmbeddings,
    OpenAIEmbeddings,
)
from app.knowledge.infrastructure.config import get_gemini_settings, get_openai_settings
from app.knowledge.infrastructure.dependencies import build_embeddings, embeddings_configured

# provider selection (AI_PROVIDER, docs/decisions/0025). Only the
# environment is set here; clients are created but never called

SECRET = "test-key-not-real"
SETTINGS = (
    "AI_PROVIDER", "OPENAI_API_KEY", "OPENAI_CHAT_MODEL", "OPENAI_EMBEDDING_MODEL",
    "GEMINI_API_KEY", "GEMINI_CHAT_MODEL", "GEMINI_EMBEDDING_MODEL", "GEMINI_REASONING_EFFORT",
)


@pytest.fixture
def env(monkeypatch):
    for name in SETTINGS:
        monkeypatch.setenv(name, "")

    def set_env(**values):
        for name, value in values.items():
            monkeypatch.setenv(name, value)

    return set_env


GEMINI = {
    "AI_PROVIDER": "gemini", "GEMINI_API_KEY": SECRET,
    "GEMINI_CHAT_MODEL": "gemini-3.5-flash-lite", "GEMINI_EMBEDDING_MODEL": "gemini-embedding-2",
}


def test_openai_stays_the_default_and_unchanged(env):
    env(OPENAI_API_KEY=SECRET, OPENAI_CHAT_MODEL="gpt-model")

    assert isinstance(build_embeddings(), OpenAIEmbeddings)
    chat = build_chat_model()
    assert isinstance(chat, OpenAIChat)
    assert chat._reasoning_effort is None
    assert copilot_configured() and embeddings_configured()
    # the existing default embedding model still applies
    assert get_openai_settings().embedding_model == "text-embedding-3-small"


def test_openai_without_a_chat_model_is_not_configured_for_the_copilot(env):
    env(OPENAI_API_KEY=SECRET)

    assert embeddings_configured()
    assert build_chat_model() is None
    assert not copilot_configured()


def test_gemini_selects_both_gemini_adapters(env):
    env(**GEMINI)

    assert isinstance(build_embeddings(), GeminiEmbeddings)
    chat = build_chat_model()
    assert isinstance(chat, OpenAIChat)
    assert str(chat._client.base_url) == GEMINI_OPENAI_BASE_URL
    assert chat._model == "gemini-3.5-flash-lite"
    assert chat._reasoning_effort == "minimal"
    assert copilot_configured() and embeddings_configured()


# each provider brings its own evidence threshold (docs/decisions/0028):
# Gemini's is provisional, calibrated on a small synthetic set; OpenAI's is
# the original, uncalibrated 0.30
@pytest.mark.parametrize(
    ("settings", "threshold"),
    [(GEMINI, 0.60), ({"OPENAI_API_KEY": SECRET}, 0.30), ({}, 0.30)],
)
def test_each_provider_brings_its_own_similarity_threshold(env, settings, threshold):
    env(**settings)

    assert build_embeddings().min_similarity == threshold


def test_gemini_ignores_the_openai_key_and_vice_versa(env):
    # an OpenAI key never makes Gemini configured, and the other way round
    env(AI_PROVIDER="gemini", OPENAI_API_KEY=SECRET, OPENAI_CHAT_MODEL="gpt-model")
    assert not embeddings_configured() and not copilot_configured()

    env(AI_PROVIDER="openai", OPENAI_API_KEY="", **{k: v for k, v in GEMINI.items() if k != "AI_PROVIDER"})
    assert not embeddings_configured() and not copilot_configured()


@pytest.mark.parametrize(
    "missing", ["GEMINI_API_KEY", "GEMINI_CHAT_MODEL", "GEMINI_EMBEDDING_MODEL"]
)
def test_gemini_with_a_missing_setting_is_not_configured(env, missing):
    env(**{**GEMINI, missing: ""})

    assert not copilot_configured()
    if missing == "GEMINI_CHAT_MODEL":
        assert embeddings_configured()  # documents can still be indexed
        assert build_chat_model() is None
    else:
        assert not embeddings_configured()
        assert isinstance(build_embeddings(), NoEmbeddings)


@pytest.mark.parametrize("provider", ["anthropic", "gemini2", "open ai"])
def test_an_unknown_provider_turns_ai_features_off(env, provider):
    env(**{**GEMINI, "AI_PROVIDER": provider}, OPENAI_API_KEY=SECRET, OPENAI_CHAT_MODEL="gpt-model")

    assert isinstance(build_embeddings(), NoEmbeddings)
    assert build_chat_model() is None
    assert not copilot_configured()


def test_the_provider_name_is_not_case_sensitive(env):
    env(**{**GEMINI, "AI_PROVIDER": " Gemini "})

    assert isinstance(build_embeddings(), GeminiEmbeddings)


@pytest.mark.parametrize("effort", ["low", "medium", "high", "MINIMAL"])
def test_a_documented_reasoning_effort_can_be_chosen(env, effort):
    env(**GEMINI, GEMINI_REASONING_EFFORT=effort)

    assert build_chat_model()._reasoning_effort == effort.lower()


@pytest.mark.parametrize("effort", ["none", "max", "1"])
def test_an_unsupported_reasoning_effort_keeps_gemini_off(env, effort):
    env(**GEMINI, GEMINI_REASONING_EFFORT=effort)

    assert get_gemini_settings() is None
    assert not copilot_configured()


def test_settings_never_show_the_key(env):
    env(**GEMINI, OPENAI_API_KEY=SECRET)

    assert SECRET not in repr(get_gemini_settings())
    assert SECRET not in repr(get_openai_settings())


# an embedding model id that the adapter would refuse (it goes into the
# request URL) is a configuration error: Gemini stays off, so the Copilot
# reports "not configured" instead of failing on every question
@pytest.mark.parametrize(
    "model", ["models/gemini-embedding-2", "Gemini-Embedding-2", "../other", "gemini-embedding-2?x=1", "a b"]
)
def test_an_invalid_gemini_embedding_model_id_is_not_configured(env, model):
    env(**{**GEMINI, "GEMINI_EMBEDDING_MODEL": model})

    assert get_gemini_settings() is None
    assert not embeddings_configured()
    assert not copilot_configured()
    assert isinstance(build_embeddings(), NoEmbeddings)  # never raises
    assert build_chat_model() is None


# the same through the real API, with the real wiring: the status says not
# configured and a question is refused with 503, never a 500
def test_the_api_reports_an_invalid_embedding_model_as_not_configured(env, client, sign_in_as):
    env(**{**GEMINI, "GEMINI_EMBEDDING_MODEL": "models/gemini-embedding-2"})
    sign_in_as("user_employee")

    assert client.get("/ai/status").json() == {"configured": False}
    response = client.post("/ai/ask", json={"question": "What is our travel budget?"})
    assert response.status_code == 503
    assert response.json() == {"detail": "The Copilot is not configured"}
