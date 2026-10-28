import re
import unicodedata
from enum import Enum

# which path a message takes (docs/decisions/0026). Deterministic, no model
# call, judged on the whole message. General conversation is the default:
# explanations, learning, advice, programming help and small talk are
# answered by the chat model. A message goes to the document-grounded path
# when anything in it points at the user's own organization or its documents
# ("our budget", "the travel policy", "AndesFulfill's procedure", "according
# to the documents"), even if it also asks something general: general
# questions are asked separately, so general knowledge is never presented as
# company information


class Route(Enum):
    # answered by the chat model without documents, never shown as sourced
    GENERAL = "general"
    # the secure RAG path: authorized retrieval, citations, refusals
    DOCUMENTS = "documents"


# whole phrases, compared after normalization (lowercase, no accents)
SMALL_TALK = frozenset({
    "hola", "holi", "buenas", "buenos dias", "buen dia", "buenas tardes", "buenas noches",
    "que tal", "como estas", "como esta", "gracias", "muchas gracias", "mil gracias",
    "de nada", "adios", "hasta luego", "nos vemos", "chao", "chau", "saludos", "perfecto",
    "genial", "vale", "ok", "okay", "hi", "hello", "hey", "hi there", "hello there",
    "good morning", "good afternoon", "good evening", "how are you", "thanks", "thank you",
    "thanks a lot", "bye", "goodbye", "see you", "cheers", "great", "cool", "nice", "got it",
})

# how a general request starts; used to recognize the general part of a
# mixed message and to leave a document conversation
GENERAL_OPENINGS = (
    "que es", "que son", "que significa", "explica", "explicame", "explicar", "define",
    "describe", "describeme", "como funciona", "como funcionan", "dame informacion",
    "cuentame", "hablame", "ensename", "ayudame a entender", "resume el concepto",
    "what is", "what are", "whats", "what does", "explain", "define", "describe",
    "how does", "how do", "tell me about", "give me information", "teach me",
    "help me understand", "can you explain", "could you explain", "please explain",
    "i want to learn", "quiero aprender",
    # advice, writing and other everyday requests
    "how to", "how can i", "how should i", "tips", "give me tips", "best practices",
    "what are some", "write", "draft", "create", "generate", "suggest", "recommend",
    "compare", "summarize the concept", "can you help", "help me", "como", "como puedo",
    "consejos", "dame consejos", "dame ideas", "mejores practicas", "escribe", "redacta",
    "crea", "genera", "sugiere", "recomienda", "compara", "ayudame",
)
GENERAL_MARKERS = ("generally", "in general", "en general", "general", "generalmente", "conceptually")

# nouns that, with "the", "our", "my" or a name's possessive, mean the
# organization's own: "the travel budget", "el procedimiento de inventario"
INTERNAL_NOUNS = (
    "budget", "budgets", "policy", "policies", "procedure", "procedures", "handbook",
    "salary", "salaries", "payroll", "allowance", "allowances", "reimbursement",
    "reimbursements", "headcount", "contract", "contracts", "invoice", "invoices",
    "org chart", "presupuesto", "presupuestos", "politica", "politicas", "procedimiento",
    "procedimientos", "sueldo", "sueldos", "salario", "salarios", "nomina", "viatico",
    "viaticos", "reembolso", "reembolsos", "contrato", "contratos", "factura", "facturas",
    "organigrama", "reglamento", "normativa",
)
# general topics that are the organization's only with "our", "my" or a
# name's possessive: "our inventory", but "explain inventory management"
OWNED_NOUNS = INTERNAL_NOUNS + (
    "inventory", "stock", "warehouse", "warehouses", "process", "processes", "team",
    "department", "office", "offices", "employees", "employee", "staff", "customers",
    "clients", "suppliers", "vendors", "manager", "boss", "project", "projects", "sales",
    "revenue", "strategy", "goals", "kpis", "data", "systems", "inventario", "almacen",
    "bodega", "proceso", "procesos", "equipo", "departamento", "oficina", "empleados",
    "personal", "clientes", "proveedores", "jefe", "gerente", "proyecto", "proyectos",
    "ventas", "ingresos", "estrategia", "metas", "datos", "sistemas",
)
DOCUMENT_NOUNS = (
    "document", "documents", "documentation", "docs", "file", "files", "pdf", "pdfs",
    "report", "reports", "documento", "documentos", "documentacion", "archivo", "archivos",
    "informe", "informes",
)

DEFINITE = r"(?:the|this|that|these|those|el|la|los|las|este|esta|estos|estas|ese|esa)"
OWNERS = r"(?:our|ours|my|mi|mis|nuestro|nuestra|nuestros|nuestras)"
# up to two words between a determiner and its noun: "the parental leave policy"
_GAP = r"(?:\s+[a-z0-9]+){0,2}\s+"


def _words(nouns: tuple[str, ...]) -> str:
    return "(?:" + "|".join(re.escape(n) for n in nouns) + r")\b"


ORGANIZATION_SIGNALS = (
    # "the travel budget", "el procedimiento", "our salaries"
    re.compile(rf"\b(?:{DEFINITE}|{OWNERS}){_GAP}{_words(INTERNAL_NOUNS)}"),
    # "our inventory", "my team", "nuestros clientes"
    re.compile(rf"\b{OWNERS}{_GAP}{_words(OWNED_NOUNS)}"),
    # "the company", "our organization", "la empresa", "mi empresa"
    re.compile(rf"\b(?:{DEFINITE}|{OWNERS})\s+(?:company|organization|organisation|firm|business|empresa|compania|organizacion|firma)\b"),
    # "the documents", "our documentation", "los archivos", "approved"
    re.compile(rf"\b(?:{DEFINITE}|{OWNERS}|uploaded|approved|internal|subidos|aprobados?){_GAP}{_words(DOCUMENT_NOUNS)}"),
    # "internal", "approved", "in-house": rarely about anything else
    re.compile(r"\b(?:internal|internally|in house|interno|interna|internos|internas|aprobado|aprobada|approved)\b"),
    # "according to", "what does X say", "qué dice"
    re.compile(r"\b(?:according to|segun (?:el|la|los|las|nuestro|nuestra|nuestros|nuestras)|what do(?:es)? .{1,60} say|que dicen? (?:el|la|los|las|nuestro|nuestra))\b"),
    # how the organization works: "how do we", "do we have", "tenemos"
    re.compile(r"\b(?:how do we|what do we|do we have|we have to|do we need|como hacemos|que hacemos|tenemos que|tenemos un|tenemos una)\b"),
)
# a name's possessive before an organization noun: "AndesFulfill's inventory"
# (capitalized, and not a contraction such as "What's" or "It's")
POSSESSIVE_NAME = re.compile(
    r"\b(?!(?:What|That|It|Let|Here|There|Who|Where|How|She|He|Everyone|Nobody)['’]s)"
    rf"[A-Z][\w-]*['’]s(?:\s+[a-z0-9]+){{0,2}}\s+(?:{'|'.join(re.escape(n) for n in OWNED_NOUNS)})\b"
)
# ... or after it in Spanish: "el inventario de AndesFulfill"
SPANISH_OWNER = re.compile(rf"\b{_words(OWNED_NOUNS)}(?:\s+[a-z]+){{0,2}}\s+de\s+[A-Z][\w-]+")

_CODE =re.compile(r"```|`[^`]+`|\b(?:def|function|class|import|return|select|const|var|let)\b[^.]*[({=]")


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    plain = plain.replace("’", "'")
    return " ".join(re.sub(r"[^a-z0-9']+", " ", plain).split())


def _plain_words(text: str) -> str:
    return normalize(text).replace("'", "")


# the message without leading small talk: "Hola, ¿qué es RAG?" → "que es
# rag"; "Hola, gracias" → "" (nothing is asked)
def _without_greeting(text: str) -> str:
    words = _plain_words(text).split()
    while words:
        for size in range(min(3, len(words)), 0, -1):
            if " ".join(words[:size]) in SMALL_TALK:
                words = words[size:]
                break
        else:
            break
    return " ".join(words)


def points_at_organization(text: str) -> bool:
    plain = _plain_words(text)
    # code is general programming help: "our function", "my class" are not
    # about the organization; only explicit document references count
    signals = ORGANIZATION_SIGNALS[3:4] if _CODE.search(text) else ORGANIZATION_SIGNALS
    if any(signal.search(plain) for signal in signals):
        return True
    return bool(POSSESSIVE_NAME.search(text) or SPANISH_OWNER.search(_deaccent(text)))


def _deaccent(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def asks_generally(text: str) -> bool:
    plain = _plain_words(text)
    starts = any(plain == o or plain.startswith(o + " ") for o in GENERAL_OPENINGS)
    return starts or any(re.search(rf"\b{m}\b", plain) for m in GENERAL_MARKERS)


_INTERNAL_NOUN = re.compile(r"\b" + _words(INTERNAL_NOUNS))


# a message with an internal noun such as budget or policy but no general
# request is a search for the organization's own ("travel budget",
# "vacation policy"); "what is a budget?" asks generally
def _searches_internal(message: str, request: str) -> bool:
    return bool(_INTERNAL_NOUN.search(_plain_words(message))) and not asks_generally(request)


# previous_route is the route of the conversation's last answer: a follow-up
# such as "and in dollars?" after a document answer stays on the document
# path, unless it is only small talk or clearly a new general request
def route(message: str, previous_route: Route | None = None) -> Route:
    request = _without_greeting(message)
    if points_at_organization(message) or _searches_internal(message, request):
        return Route.DOCUMENTS
    if not request:
        return Route.GENERAL
    if previous_route is Route.DOCUMENTS and not asks_generally(request):
        return Route.DOCUMENTS
    return Route.GENERAL
