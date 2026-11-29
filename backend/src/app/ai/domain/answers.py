import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from uuid import UUID

# the Copilot's grounding rules (specification §7–8, docs/decisions/0022,
# 0028)

MAX_QUESTION_CHARS = 2000
# context sent to the model: kept small for cost and latency (decision 79)
CONTEXT_CHAR_BUDGET = 12_000
MAX_SOURCES = 6
EXCERPT_CHARS = 300

# shown when the model's reply cannot be shown: an organization answer that
# fails the citation checks, a reply that takes details from the sources
# without citing them, or an empty reply. The model writes its own "not
# found" replies, in the user's language (NOT_FOUND below)
INSUFFICIENT_EVIDENCE = (
    "I could not find enough information about this in the documents you can access, "
    "so I will not guess. Try rephrasing the question or ask a document owner."
)
# a "not found" reply longer than this is not shown as written
MAX_NOT_FOUND_CHARS = 300

# a citation marker: one source number, or several in one bracket, as
# models write them ("[1]", "[1, 2, 3]"); "[1][2]" is two markers
CITATION = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")

# the model starts every reply with one of these marks (docs/decisions/0028):
# GENERAL — not about the user's organization, answered from general
# knowledge; DOCUMENTS — answered from the cited sources; NOT_FOUND — about
# the organization, but the sources do not answer it. Upper case only, so a
# reply that merely starts with "General ..." is not taken as a mark
MARK = re.compile(r"^[\s*#`_]*(GENERAL|DOCUMENTS|NOT_FOUND)(?![A-Za-z_])[*`_]*:?")

# the checks below look only at specifics: numbers, codes and similar
# identifiers, emails and links, and passages copied word for word. They
# work the same in any language, and are a defensive layer, not a guarantee:
# a paraphrased or translated fact without such specifics passes them
# a number: thousands groups only after one to three digits ("15 000",
# "15.000", "1,000.50"), so two numbers next to each other ("2026 500") stay
# two; _value reads what it is worth
_NUMBER = re.compile(r"\d{1,3}(?:[.,   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")
_SEPARATOR = re.compile(r"[.,   ]")
# codes are written in Latin letters and digits ("STOCK-DELTA-6419"), so a
# run of other letters next to a number ("上限は15") is not taken as a code
_CODE = re.compile(r"[A-Za-z0-9]+(?:[-_/][A-Za-z0-9]+)*")
_LINK = re.compile(r"(?:https?://|www\.)\S+|[^\s@]+@[^\s@]+\.\w+", re.IGNORECASE)
_LIST_MARKER = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")
# after . ! ? and a space, or after a Chinese or Japanese full stop, which
# needs no space
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|(?<=[。！？])")
_LEADING_CITATIONS = re.compile(rf"^\s*(?:{CITATION.pattern}\s*)+")
# this many words in a row, word for word, count as copied from a source
COPIED_WORDS = 8


class Route(Enum):
    # from general knowledge, never grounded and never shown with sources
    GENERAL = "general"
    # about the organization: grounded in cited sources, or a refusal
    DOCUMENTS = "documents"


def _cited_numbers(marker_group: str) -> list[int]:
    return [int(number) for number in marker_group.split(",")]


class InvalidQuestion(ValueError):
    pass


def check_question(raw: str) -> str:
    question = " ".join(raw.split())
    if not question:
        raise InvalidQuestion("Enter a question")
    if len(question) > MAX_QUESTION_CHARS:
        raise InvalidQuestion("The question is too long")
    return question


@dataclass(frozen=True)
class Source:
    number: int
    document_id: UUID
    filename: str
    location: str | None
    excerpt: str
    # the full text the model was given; only used to check the reply,
    # never sent to the browser
    content: str = ""


# why the model's reply was not shown, for diagnostics only
# (docs/decisions/0032): a fixed reason code, how many unsupported items of
# each kind (number, code, link, passage) and which sentence, counted from 1.
# Never the items themselves or any text
@dataclass(frozen=True)
class Rejection:
    reason: str
    kinds: tuple[tuple[str, int], ...] = ()
    sentence: int | None = None


@dataclass(frozen=True)
class Answer:
    text: str
    # True only when the text is an answer supported by cited sources
    grounded: bool
    # the cited sources, shown with a grounded answer; empty otherwise
    sources: tuple[Source, ...]
    route: Route = Route.DOCUMENTS
    # every source the model was given, for any answer: stored with it and
    # never shown beyond the cited ones, so the answer is hidden once any of
    # them is no longer accessible (decision 60, docs/decisions/0029), since
    # it may draw on them without citing
    context: tuple[Source, ...] = ()
    # set only when the model's reply was refused by the checks below
    rejection: Rejection | None = None


def refusal(
    text: str = INSUFFICIENT_EVIDENCE,
    context: tuple[Source, ...] = (),
    rejection: Rejection | None = None,
) -> Answer:
    return Answer(text, grounded=False, sources=(), context=context, rejection=rejection)


# what a number is worth, written one way: digits of any script, thousands
# separators dropped, the decimal part kept ("3.5" and "35" differ; "1,5" is
# 1.5; "1,000.50", "1.000,5" and "1000.5" are equal). The last separator is a
# decimal point when its group is not three digits, when the number starts
# with 0 or with more than three digits, or when it differs from the one
# before it. Otherwise it groups thousands, so a lone "1.500" or "1,500" is
# read as 1500 (docs/decisions/0028). A minus sign is not part of the value
def _value(found: str) -> str:
    groups = ["".join(str(unicodedata.digit(ch)) for ch in g) for g in _SEPARATOR.split(found)]
    separators = _SEPARATOR.findall(found)
    decimal = bool(separators) and separators[-1] in ".," and (
        len(groups[-1]) != 3
        or groups[0] == "0"
        or len(groups[0]) > 3
        or (len(separators) > 1 and separators[-1] != separators[-2])
    )
    whole = "".join(groups[:-1] if decimal else groups).lstrip("0") or "0"
    fraction = groups[-1].rstrip("0") if decimal else ""
    return f"{whole}.{fraction}" if fraction else whole


# numbers (by value), identifiers (a token mixing letters and digits, or an
# upper-case code such as "HR-EXC"), emails and links; numbers with fewer
# than min_digits digits are left out
def _specifics(text: str, min_digits: int = 1) -> set[str]:
    numbers = {_value(found) for found in _NUMBER.findall(text)}
    identifiers = {
        token.casefold()
        for token in _CODE.findall(text)
        if (any(ch.isalpha() for ch in token) and any(ch.isdigit() for ch in token))
        or (len(token) >= 4 and token.isupper() and any(ch in "-_/" for ch in token))
    }
    links = {link.casefold() for link in _LINK.findall(text)}
    long_enough = {n for n in numbers if sum(ch.isdigit() for ch in n) >= min_digits}
    return long_enough | identifiers | links


def _passages(text: str) -> set[str]:
    words = re.findall(r"\w+", text.casefold())
    return {" ".join(words[i:i + COPIED_WORDS]) for i in range(len(words) - COPIED_WORDS + 1)}


# everything the model saw of these sources, as the checks read it
def _source_text(sources: Iterable[Source]) -> str:
    return "\n".join(f"{s.filename} {s.location or ''} {s.content or s.excerpt}" for s in sources)


# the details of a text taken from the sources that the user did not write
# themselves: numbers of two or more digits, codes and links, and copied
# passages
def _taken(text: str, sources: list[Source], user_text: str) -> tuple[set[str], set[str]]:
    source_text = _source_text(sources)
    taken = (_specifics(text, min_digits=2) & _specifics(source_text)) - _specifics(user_text)
    copied = (_passages(text) & _passages(source_text)) - _passages(user_text)
    return taken, copied


# whether a text uses details from the sources that the user did not write
# themselves: a number of two or more digits, a code, a link, or a copied
# passage
def _takes_from(text: str, sources: list[Source], user_text: str) -> bool:
    taken, copied = _taken(text, sources, user_text)
    return bool(taken or copied)


# how many items of each kind, for a Rejection; the items are never kept
def _kinds(specifics: Iterable[str], passages: int = 0) -> tuple[tuple[str, int], ...]:
    counts: Counter[str] = Counter()
    for item in specifics:
        if _LINK.search(item):
            counts["link"] += 1
        elif re.fullmatch(r"\d+(?:\.\d+)?", item):
            counts["number"] += 1
        else:
            counts["code"] += 1
    if passages:
        counts["passage"] = passages
    return tuple(sorted(counts.items()))


# sentences in any script, line by line without list numbering ("1. ",
# "- "). A citation written after the full stop ("... euros. [1]") belongs
# to the sentence before it, also when more text follows on the same line,
# or when it stands alone on its own line. Abbreviations such as "i.e." also
# end a sentence: that can only cause a refusal, never let a claim through
def _sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for line in text.splitlines():
        for index, part in enumerate(_SENTENCE_BREAK.split(_LIST_MARKER.sub("", line))):
            leading = _LEADING_CITATIONS.match(part)
            rest = part[leading.end():] if leading else part
            alone = not rest.strip(" .,;:。")
            if leading and sentences and (index > 0 or alone):
                sentences[-1] += " " + leading.group(0).strip()
                part = rest
            if part.strip(" .,;:。"):
                sentences.append(part)
    return sentences


# keeps an organization answer only if it passes every check: it cites at
# least one source and only sources that were provided; every number and
# code in a cited sentence appears in the sources it cites, whatever the
# user wrote, so a figure from a leading question ("is it 99,999?") can
# never be confirmed with a citation; an uncited sentence holds no number
# or code the user did not write, and no passage copied from a source.
# Anything else refuses the whole answer, and nothing is silently removed.
# Only numbers, codes and copied passages are checked, never what a
# sentence means
def ground(model_text: str, sources: list[Source], user_text: str = "") -> Answer:
    text = model_text.strip()
    context = tuple(sources)
    by_number = {s.number: s for s in sources}
    cited = {n for group in CITATION.findall(text) for n in _cited_numbers(group)}
    # each refusal below records why, as a code and counts (Rejection); the
    # checks themselves decide exactly as before
    if not text:
        return refusal(context=context, rejection=Rejection("empty_reply"))
    if not cited:
        return refusal(context=context, rejection=Rejection("no_citation"))
    if not cited <= by_number.keys():
        return refusal(context=context, rejection=Rejection("unknown_source"))
    allowed = _specifics(user_text)
    for position, sentence in enumerate(_sentences(text), start=1):
        numbers = {n for group in CITATION.findall(sentence) for n in _cited_numbers(group)}
        claim = CITATION.sub("", sentence)
        if numbers:
            supported = _specifics(_source_text(by_number[n] for n in numbers))
            if not _specifics(claim) <= supported:
                unsupported = _specifics(claim) - supported
                return refusal(context=context, rejection=Rejection(
                    "cited_sentence_unsupported", _kinds(unsupported), position))
        elif not _specifics(claim) <= allowed:
            return refusal(context=context, rejection=Rejection(
                "uncited_sentence_specifics", _kinds(_specifics(claim) - allowed), position))
        elif _takes_from(claim, sources, user_text):
            taken, copied = _taken(claim, sources, user_text)
            return refusal(context=context, rejection=Rejection(
                "uncited_sentence_from_source", _kinds(taken, len(copied)), position))
    return Answer(text, grounded=True, sources=tuple(s for s in sources if s.number in cited))


# a model-written "not found" reply is shown only if it is short and plain:
# no citations, links, numbers or codes beyond what the user wrote, so no
# detail from the sources can hide inside a refusal
def _plain_refusal(text: str, user_text: str) -> bool:
    return (
        0 < len(text) <= MAX_NOT_FOUND_CHARS
        and len(_sentences(text)) <= 2
        and not CITATION.search(text)
        and not _LINK.search(text)
        and _specifics(text) <= _specifics(user_text)
    )


# turns the model's marked reply into what the user sees. Only a DOCUMENTS
# reply can be grounded, and only through ground(); a reply without a known
# mark is treated as DOCUMENTS, so it is shown only if it passes the same
# checks. A GENERAL reply that takes details from the sources is refused;
# GENERAL replies lose any citation markers, so they never look sourced.
# user_text is what the user wrote in this conversation: their own numbers
# and codes may always be repeated
def interpret(model_text: str, sources: list[Source], user_text: str = "") -> Answer:
    text = model_text.strip()
    mark = MARK.match(text)
    if mark is None:
        return ground(text, sources, user_text)
    kind, body = mark.group(1), text[mark.end():].strip()
    if kind == "DOCUMENTS":
        return ground(body, sources, user_text)
    context = tuple(sources)
    if kind == "NOT_FOUND":
        if _plain_refusal(body, user_text):
            return refusal(body, context)
        return refusal(INSUFFICIENT_EVIDENCE, context, Rejection("not_found_not_plain"))
    body = CITATION.sub("", body).strip()
    if not body:
        return refusal(context=context, rejection=Rejection("empty_reply"))
    if _takes_from(body, sources, user_text):
        taken, copied = _taken(body, sources, user_text)
        return refusal(context=context, rejection=Rejection(
            "general_from_source", _kinds(taken, len(copied))))
    return Answer(body, grounded=False, sources=(), route=Route.GENERAL, context=context)
