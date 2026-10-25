from typing import Protocol

from app.knowledge.application.ports import RetrievedChunk


class ChatUnavailable(Exception):
    pass


# the language model behind an abstraction (specification §7: provider
# abstraction, OpenAI initial). One system message and one user message in,
# the model's text out
class ChatModel(Protocol):
    def complete(self, system: str, user: str, max_tokens: int) -> str: ...


# reranking behind a small abstraction (specification decision 71); the
# initial implementation keeps the hybrid retrieval's fused order
class Reranker(Protocol):
    def rerank(self, question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]: ...
