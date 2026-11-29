# 0026. General conversation alongside document-grounded answers

- **Status:** Superseded by 0028 (accepted 2026-11-28): the router and the
  separate general path are replaced by one answering path. Previously
  accepted for implementation (requested by Martin, 2026-10-26). The
  amendment to specification decisions 42 and 44 below is still pending
  approval.
- **Date:** 2026-10-26

## Context

Every message went through the document-grounded path (0022): retrieval
over the caller's authorized documents, a prompt that answers only from
numbered sources, and a refusal unless the answer cites one. A greeting such
as "Hola" therefore always received "I could not find enough information…",
and its text was sent to the embedding provider. Martin asked for natural
conversation and general questions answered by the configured model (Gemini
when `AI_PROVIDER=gemini`, 0025), while enterprise questions keep the secure
path unchanged.

This conflicts with two entries of the specification's decision register:

- **42:** "Every AI answer shows sources."
- **44:** "State insufficient enterprise information; no hallucinated/general
  answer."

Section 2.3 limits Internet knowledge "for factual enterprise answers", and
decision 136 asks for clarifying questions when intent is unclear; neither
covers greetings or general questions.

## Decision

- **Paths chosen per message by a deterministic router**
  (`ai/domain/intent.py`, no extra model call). **General is the default**:
  small talk, explanations, learning, advice, writing, general concepts and
  programming help. A message takes the **document path** when, in Spanish
  or English, it points at the user's own organization or its documents:
  - an owner with an organization noun: "our inventory", "my salary",
    "nuestros clientes", "AndesFulfill's procedure", "el procedimiento de
    inventario de AndesFulfill";
  - "the" (or el/la/este…) with a strongly internal noun such as budget,
    policy, procedure, handbook, salary, allowance, contract or invoice: "the
    travel budget", "la política de viajes";
  - the organization itself ("the company", "nuestra empresa"), "internal",
    "approved", the documents ("the documents", "según el manual",
    "according to", "what does … say"), or how it works ("how do we…",
    "tenemos que…");
  - a strongly internal noun without any general request: "travel budget",
    "vacation policy" (but "what is a budget?" is general).

  The router judges the whole message. In code ("```", inline code), "our"
  and "my" are about the code and only explicit references to the documents
  count. A follow-up with no new request ("and in dollars?", "what about
  hotels?", "gracias, ¿y para los gerentes?") stays on the path of the
  conversation's last answer, so a document conversation keeps its context;
  small talk or a new general request ("Hola, ¿qué es RAG?") leaves it. A
  greeting before an organization question ("Hola, ¿cuál es nuestro
  presupuesto?") does not make it general.
- **Mixed messages** ("Explain inventory management generally, and tell me
  our company's inventory policy") take **only the document path**, whole:
  one answer, cited or refused. Their general part is answered only if the
  documents support it, never from general knowledge, so it cannot be
  mistaken for company information. General questions are asked separately,
  and the Copilot screen says so.
- **Document path:** unchanged: authorized retrieval, evidence threshold,
  `<source>` blocks, citation check, refusal when evidence is insufficient,
  no model call without evidence.
- **General path** (`ai/application/general_answer.py`): the configured chat
  model with its own system prompt and nothing else. No embeddings, no
  retrieval, no documents. The prompt says it has no access to company
  documents and must never state, guess or invent facts about the
  organization; such questions are pointed back to the documents. This is
  the second line of defence if the router lets one through. Citation-like
  markers are removed from the reply.
- **History:** a general answer receives only the user's own messages and
  earlier general answers. Answers from the document path, and therefore
  any document content, are never included. The document path's history
  rules (0024) are unchanged.
- **Presentation:** `POST /ai/ask` and reopened conversations gain
  `mode: "documents" | "general"`. A general answer is always
  `grounded: false` with no sources, and the screen labels it "General
  answer · not from your documents". It is stored with `grounded` left
  empty (no schema change) and, having no sources, is never hidden.
- **Unchanged:** authentication, authorization, the per-user rate limit
  (both paths), `ai.ask` audit events without question text, and error
  handling (`CopilotUnavailable`, nothing stored on failure).

## Proposed amendment to the specification (pending approval)

- **42:** "Every AI answer drawn from enterprise documents shows sources.
  General conversational answers show no sources and are labelled as not
  coming from the documents."
- **44:** "For enterprise questions, state insufficient enterprise
  information; no hallucinated or general answer is presented as enterprise
  information."

## Consequences

- Limitations of the router (word lists, Spanish and English only):
  - towards the documents: "the" with an internal noun or "how do we" in a
    general question ("Explain the budget of a typical startup", "How do we
    compute big-O?") is treated as internal and refused if the documents do
    not cover it;
  - towards general: an organization question with no owner, internal noun
    or document reference ("what is the dress code?", "¿cuánto cobra
    María?") is answered generally. The general prompt forbids inventing
    facts about the organization and the answer is labelled as not from the
    documents, so it is never presented as company information;
  - a mixed message gets no general explanation; its user asks the general
    question again on its own;
  - a follow-up that is really a new general question but has no general
    wording ("and Python?") after a document answer stays on the document
    path and is refused if the documents do not cover it.
- General answers use the provider's general knowledge; with the Gemini free
  tier the message goes to Google (0025), so synthetic data only.
- Greetings no longer send their text to the embedding provider.
- Pending: clarifying questions (decision 136), and routing language
  coverage beyond Spanish and English.

## Alternatives considered

- **A model call to classify intent:** more flexible, but doubles cost and
  latency and adds a prompt-injection surface to the routing decision.
- **Letting the document prompt answer without citations:** would weaken the
  citation check that makes enterprise answers verifiable.
- **A fixed, non-AI reply to greetings only:** safest, but does not meet the
  request for natural conversation and general questions.
- **Splitting mixed messages into a general answer and a document answer:**
  built and tested, then dropped for the MVP (Martin, 2026-10-27): it needed
  clause splitting, two model calls per message and an extra API field, for
  little benefit over asking the general question separately.
