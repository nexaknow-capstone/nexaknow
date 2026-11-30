import logging
import re

from app.ai.application.ports import ChatUnavailable

logger = logging.getLogger(__name__)
# restricted answer diagnostics (docs/decisions/0032): why the provider
# stopped and how many tokens it used; never the prompt or the reply
DIAGNOSTICS = logging.getLogger("app.ai.diagnostics")
_REASON = re.compile(r"[a-z_]{1,32}")

# Google's OpenAI-compatible endpoint (docs/decisions/0025). Fixed here, so
# a Gemini key can only ever be sent to Google
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


# implements ChatModel with OpenAI chat completions (docs/decisions/0022),
# and with Gemini through Google's OpenAI-compatible endpoint (0025). The
# model id comes from configuration; errors are logged by type only, never
# with the key, the prompt or document text. reasoning_effort is sent only
# when set (Gemini), so OpenAI requests are unchanged
class OpenAIChat:
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
        base_url: str | None = None,
        reasoning_effort: str | None = None,
    ):
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key, base_url=base_url, timeout=timeout_seconds, max_retries=1
        )
        self._model = model
        self._reasoning_effort = reasoning_effort

    @classmethod
    def for_gemini(cls, api_key: str, model: str, reasoning_effort: str) -> "OpenAIChat":
        return cls(api_key, model, base_url=GEMINI_OPENAI_BASE_URL, reasoning_effort=reasoning_effort)

    def complete(self, system: str, user: str, max_tokens: int) -> str:
        options = {} if self._reasoning_effort is None else {"reasoning_effort": self._reasoning_effort}
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                max_completion_tokens=max_tokens,
                **options,
            )
        except Exception as error:  # noqa: BLE001 - every provider error is "unavailable"
            logger.warning("chat completion failed: %s", type(error).__name__)
            raise ChatUnavailable(type(error).__name__) from None
        choice = response.choices[0] if response.choices else None
        _log_completion(choice, getattr(response, "usage", None))
        return (choice.message.content or "") if choice else ""


# finish_reason is a short provider code ("stop", "length"); anything else is
# logged as "other", and token counts only when they are numbers
def _log_completion(choice: object, usage: object) -> None:
    reason = getattr(choice, "finish_reason", None)
    if not (isinstance(reason, str) and _REASON.fullmatch(reason)):
        reason = "none" if reason is None else "other"
    details = getattr(usage, "completion_tokens_details", None)
    completion = getattr(usage, "completion_tokens", None)
    reasoning = getattr(details, "reasoning_tokens", None)
    DIAGNOSTICS.info(
        "chat completion: finish_reason=%s completion_tokens=%s reasoning_tokens=%s",
        reason,
        completion if isinstance(completion, int) else "-",
        reasoning if isinstance(reasoning, int) else "-",
    )
