import logging

from app.ai.application.ports import ChatUnavailable

logger = logging.getLogger(__name__)


# implements ChatModel with OpenAI chat completions (docs/decisions/0022).
# The model id comes from OPENAI_CHAT_MODEL; errors are logged by type only,
# never with the key, the prompt or document text
class OpenAIChat:
    def __init__(self, api_key: str, model: str, timeout_seconds: float = 60.0):
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=1)
        self._model = model

    def complete(self, system: str, user: str, max_tokens: int) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                max_completion_tokens=max_tokens,
            )
        except Exception as error:  # noqa: BLE001 - every provider error is "unavailable"
            logger.warning("chat completion failed: %s", type(error).__name__)
            raise ChatUnavailable(type(error).__name__) from None
        choice = response.choices[0] if response.choices else None
        return (choice.message.content or "") if choice else ""
