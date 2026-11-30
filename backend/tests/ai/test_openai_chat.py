import logging
from types import SimpleNamespace

import openai
import pytest

from app.ai.adapters.outbound.llm.openai_chat import GEMINI_OPENAI_BASE_URL, OpenAIChat
from app.ai.application.ports import ChatUnavailable

# the chat adapter (docs/decisions/0022, 0025) with the OpenAI client
# replaced: the test sees how it is created and what it would send, and no
# request leaves the machine

SECRET = "test-key-not-real"


class FakeClient:
    created: list[dict] = []
    sent: list[dict] = []
    fail: Exception | None = None
    reply: str | None = "The budget is 5000 euros [1]."
    finish_reason: object = "stop"
    usage: object = None

    def __init__(self, **options):
        FakeClient.created.append(options)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request):
        FakeClient.sent.append(request)
        if FakeClient.fail is not None:
            raise FakeClient.fail
        message = SimpleNamespace(content=FakeClient.reply)
        choice = SimpleNamespace(message=message, finish_reason=FakeClient.finish_reason)
        return SimpleNamespace(choices=[choice], usage=FakeClient.usage)


@pytest.fixture(autouse=True)
def client(monkeypatch):
    FakeClient.created, FakeClient.sent = [], []
    FakeClient.fail, FakeClient.reply = None, "The budget is 5000 euros [1]."
    FakeClient.finish_reason, FakeClient.usage = "stop", None
    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    return FakeClient


def test_openai_requests_are_unchanged():
    answer = OpenAIChat(SECRET, "gpt-model").complete("system rules", "question and sources", 700)

    assert answer == "The budget is 5000 euros [1]."
    assert FakeClient.created == [
        {"api_key": SECRET, "base_url": None, "timeout": 60.0, "max_retries": 1}
    ]
    assert FakeClient.sent == [{
        "model": "gpt-model",
        "messages": [
            {"role": "system", "content": "system rules"},
            {"role": "user", "content": "question and sources"},
        ],
        "max_completion_tokens": 700,
    }]


def test_gemini_uses_googles_fixed_endpoint_its_model_and_minimal_reasoning():
    OpenAIChat.for_gemini(SECRET, "gemini-3.5-flash-lite", "minimal").complete("rules", "question", 700)

    assert GEMINI_OPENAI_BASE_URL == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert FakeClient.created == [{
        "api_key": SECRET, "base_url": GEMINI_OPENAI_BASE_URL, "timeout": 60.0, "max_retries": 1,
    }]
    [request] = FakeClient.sent
    assert request["model"] == "gemini-3.5-flash-lite"
    assert request["reasoning_effort"] == "minimal"
    # the answer limit and the prompt are the Copilot's, unchanged
    assert request["max_completion_tokens"] == 700
    assert request["messages"][0] == {"role": "system", "content": "rules"}


@pytest.mark.parametrize("reply", [None, ""])
def test_an_empty_reply_is_returned_as_empty_text(reply):
    # the Copilot turns it into a refusal (grounding, docs/decisions/0022)
    FakeClient.reply = reply

    assert OpenAIChat.for_gemini(SECRET, "gemini-3.5-flash-lite", "minimal").complete("r", "q", 700) == ""


def test_provider_errors_become_unavailable_without_the_key_or_the_prompt(caplog):
    caplog.set_level(logging.DEBUG)
    FakeClient.fail = RuntimeError(f"401 for key {SECRET} on CONFIDENTIAL-SYNTHETIC-MARKER")

    with pytest.raises(ChatUnavailable) as raised:
        OpenAIChat.for_gemini(SECRET, "gemini-3.5-flash-lite", "minimal").complete(
            "rules", "CONFIDENTIAL-SYNTHETIC-MARKER", 700
        )

    assert str(raised.value) == "RuntimeError"
    assert "chat completion failed: RuntimeError" in caplog.text
    assert SECRET not in caplog.text and SECRET not in str(raised.value)
    assert "CONFIDENTIAL-SYNTHETIC-MARKER" not in caplog.text


# restricted answer diagnostics (docs/decisions/0032): why the provider
# stopped and how many tokens it used, never the prompt, the reply or the key
def diagnostics(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "app.ai.diagnostics"]


def test_the_completion_log_holds_the_finish_reason_and_token_counts_only(caplog):
    caplog.set_level(logging.INFO, logger="app.ai.diagnostics")
    FakeClient.finish_reason = "length"
    FakeClient.usage = SimpleNamespace(
        completion_tokens=700, completion_tokens_details=SimpleNamespace(reasoning_tokens=120)
    )

    OpenAIChat.for_gemini(SECRET, "gemini-3.5-flash-lite", "minimal").complete(
        "rules", "CONFIDENTIAL-SYNTHETIC-MARKER", 700
    )

    assert diagnostics(caplog) == ["chat completion: finish_reason=length completion_tokens=700 reasoning_tokens=120"]
    assert "CONFIDENTIAL-SYNTHETIC-MARKER" not in caplog.text
    assert "5000" not in caplog.text and SECRET not in caplog.text


@pytest.mark.parametrize(
    ("finish_reason", "logged"),
    [("Stop: the reply mentions CONFIDENTIAL-SYNTHETIC-MARKER", "other"), (None, "none"), (3, "other")],
)
def test_an_unexpected_finish_reason_or_missing_usage_is_logged_safely(caplog, finish_reason, logged):
    caplog.set_level(logging.INFO, logger="app.ai.diagnostics")
    FakeClient.finish_reason = finish_reason
    FakeClient.usage = SimpleNamespace(completion_tokens="many", completion_tokens_details=None)

    OpenAIChat(SECRET, "gpt-model").complete("rules", "question", 700)

    assert diagnostics(caplog) == [f"chat completion: finish_reason={logged} completion_tokens=- reasoning_tokens=-"]
    assert "CONFIDENTIAL-SYNTHETIC-MARKER" not in caplog.text
