import pytest

from app.ai.domain.intent import Route, route

# message routing (docs/decisions/0026): general conversation by default;
# the document-grounded path when the message points at the user's own
# organization or its documents, even if it also asks something general


@pytest.mark.parametrize(
    "message",
    [
        # small talk
        "Hola",
        "Buenos días",
        "How are you?",
        "Gracias",
        # explanations, learning, advice and general concepts
        "Explain what RAG is",
        "Can you explain what RAG is?",
        "Give me information about operational processes",
        "What is Python?",
        "What's process mining?",
        "Dame consejos para estudiar mejor",
        "Resume el concepto de cadena de suministro",
        "What are the best practices for inventory management?",
        "¿Qué es un presupuesto base cero?",
        "Explain the difference between a policy and a procedure",
        "Help me understand how to use NexaKnow",
        "Write an email to thank a colleague",
        "What is a budget?",
        "Tips to write a good expense policy",
        "Consejos para negociar un contrato",
        # programming help, even with "our" or "my" about code
        "How do I reverse a list in Python?",
        "Why does our function return None? `def f(): pass`",
        "Fix my SQL: ```SELECT * FROM t WHERE```",
    ],
)
def test_general_messages_take_the_general_path(message):
    assert route(message) is Route.GENERAL


@pytest.mark.parametrize(
    "message",
    [
        "What is our company's inventory procedure?",
        "Summarize the approved policy.",
        "What does our internal documentation say about access control?",
        "What is the travel budget?",
        "What is the parental leave policy in Peru?",
        "What is AndesFulfill's inventory procedure?",
        "¿Cuál es el procedimiento de inventario de AndesFulfill?",
        "¿Cuántos empleados tiene nuestro equipo?",
        "What is my salary?",
        "According to the documents, who approves purchases?",
        "¿Qué dice el manual sobre devoluciones?",
        "How do we handle returns?",
        "Show me the internal escalation steps",
        # keyword searches for internal information
        "travel budget",
        "vacation policy",
        "presupuesto de viajes",
        # a greeting does not make an organization question general
        "Hola, ¿cuál es nuestro presupuesto?",
        # a follow-up within the same organization question stays on it
        "What is our budget and who approves it?",
    ],
)
def test_organization_questions_take_the_document_path(message):
    assert route(message) is Route.DOCUMENTS


# a message that also asks about the organization takes only the document
# path: its general part is never answered from general knowledge, so it
# cannot be mistaken for company information (general questions are asked
# separately)
@pytest.mark.parametrize(
    "message",
    [
        "Explain inventory management generally, and tell me our company's inventory policy",
        "Explícame qué es el inventario y dime cuál es nuestra política de inventario",
        "What is a budget? What is our travel budget?",
    ],
)
def test_mixed_messages_take_the_document_path(message):
    assert route(message) is Route.DOCUMENTS


# an ambiguous follow-up after a document answer keeps the document context
@pytest.mark.parametrize(
    "message", ["And in dollars?", "What about hotels?", "Gracias, ¿y para los gerentes?", "y en dólares?"]
)
def test_a_follow_up_stays_on_the_document_path(message):
    assert route(message, Route.DOCUMENTS) is Route.DOCUMENTS


def test_the_same_follow_up_without_a_document_answer_is_general():
    assert route("And in dollars?") is Route.GENERAL
    assert route("And in dollars?", Route.GENERAL) is Route.GENERAL


# leaving a document conversation: small talk, or a new general request
# (also after a greeting)
@pytest.mark.parametrize(
    "message", ["Thanks!", "Hola", "Explain what RAG is", "Hola, ¿qué es RAG?", "Gracias. Explain embeddings"]
)
def test_small_talk_or_a_new_general_request_leaves_a_document_conversation(message):
    assert route(message, Route.DOCUMENTS) is Route.GENERAL


def test_an_organization_question_is_never_general_after_a_general_answer():
    assert route("What is our travel budget?", Route.GENERAL) is Route.DOCUMENTS


@pytest.mark.parametrize("message", ["", "   ", "¿?", "!!!", "Hola, gracias"])
def test_a_message_without_a_request_is_general(message):
    assert route(message) is Route.GENERAL


# known limitations, kept on purpose because they err towards the documents:
# "the" with an internal noun such as policy or budget counts as the
# organization's own, as does "how do we"
@pytest.mark.parametrize(
    "message", ["Explain the budget of a typical startup", "How do we compute big-O complexity?"]
)
def test_some_general_questions_are_treated_as_internal(message):
    assert route(message) is Route.DOCUMENTS
