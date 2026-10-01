---
name: code-structure
description: Decide where backend code belongs in the Secure Enterprise AI Copilot's modular monolith — which module, and which layer (domain, application, adapters, infrastructure) — and whether a port, adapter or other abstraction is justified. Use before writing or moving backend code, when adding a feature that touches several modules or external systems, and when refactoring duplicated logic.
---

# Code Structure

The backend is a **Modular Monolith** built with **Hexagonal Architecture
(Ports & Adapters)**, **Clean Architecture / Dependency Inversion** and
**Lightweight DDD**. These are one architecture, not four. This skill
applies the Architecture Rules in AGENTS.md and the Master Product
Specification; it does not add new ones.

## Module-first layout

Each business module owns its own four layers:

```
backend/app/
├── modules/
│   ├── identity_access/
│   │   ├── domain/
│   │   ├── application/
│   │   ├── adapters/
│   │   │   ├── inbound/      # e.g. FastAPI routes
│   │   │   └── outbound/     # e.g. persistence, external providers
│   │   └── infrastructure/
│   ├── documents/
│   ├── knowledge_rag/
│   ├── ai_assistant/
│   ├── audit/
│   ├── administration/
│   └── shared/
└── main.py                   # entry point and composition root
```

Module-first is the structure confirmed by the developer. It should be
recorded in `docs/decisions/`; until then, follow it as stated here.

**Pick the module first.** Use the module responsibilities in the
specification (Architecture Principles and Boundaries). Do not create a
new module because a new folder is possible. `shared` holds only
genuinely cross-cutting primitives, never business logic placed there
for convenience.

**Crossing modules.** A module uses another module only through that
module's application layer (its use cases or the ports it exposes).
Never import another module's domain internals, adapters or database
tables. For example, Knowledge / RAG asks Identity & Access for an
authorization decision; it does not read permission tables itself.

## Dependency direction

```
infrastructure ──► adapters ──► application ──► domain
```

Arrows point toward what a layer may import.

- **domain** imports only the standard library and `shared` domain
  primitives.
- **application** imports its own domain and defines the ports it
  needs.
- **adapters** import application and domain, plus frameworks and SDKs.
- **infrastructure** may import everything, because it wires the pieces
  together.

The inner layer never imports the outer one. If domain or application
code needs FastAPI, an ORM, the OpenAI SDK, Sentry, Langfuse,
Prometheus or any other SDK, the code is in the wrong layer, or a port
is missing.

## Where code belongs

### Domain: business rules
- Entities, value objects, domain services and domain exceptions.
- Rules that would be true with no database, API or AI model involved:
  "explicit deny overrides broader access", "a document can be approved
  only while Pending Approval", "a new version inherits the access
  policy".
- No I/O, no framework types, no hidden global state.

### Application: use cases
- One use case per user or system intention ("approve document",
  "answer question").
- Coordinates the flow: load data through ports, call domain rules,
  check authorization through the owning module, save, record audit
  events, return a result.
- Defines **ports**: the contracts the use case needs from the outside
  world.
- Inputs and outputs are explicit DTOs, never ORM or framework objects.

### Adapters: translation at the edges
- **Inbound**: turn an HTTP request (or job, or event) into a use case
  call, and the result or error into a response. Request/response
  schemas and the standardized API error format live here.
- **Outbound**: implement ports using a real technology: PostgreSQL
  and pgvector repositories, OpenAI, Clerk, malware scanner, KMS, object
  storage, observability.
- Adapters translate; they do not make business decisions.

### Infrastructure: configuration and wiring
- Database engine and session setup, configuration and settings,
  dependency wiring (which adapter implements which port).
- Created once and passed in explicitly. No module-level singletons
  reached from inside business code.

## When a port is justified

Create a port when the application needs something **outside the
process or outside the module**, and at least one of these applies:

- It is an external system: database, LLM, embeddings, reranker,
  malware scanning, KMS, authentication provider, object storage.
- The specification requires it to be replaceable (AI provider,
  embedding provider, reranker, malware scanner, key management).
- It is a module boundary (one module calling another).
- It is needed to test the use case without real infrastructure.

A port with a single implementation is fine when it marks one of these
boundaries. The boundary is the justification, not the number of
implementations.

**Not a port:** pure calculations, helpers used inside one module,
formatting, or anything with no external dependency. Call it directly.

## When to keep logic local

Default to the simplest placement that respects the layers.

- Logic used by one caller stays with that caller.
- Logic repeated by two or more callers **in the same module** becomes
  a function in that module's appropriate layer.
- Logic repeated **across modules** moves to `shared` only if it is a
  true cross-cutting primitive. Otherwise prefer a little duplication
  over coupling two modules.
- Do not add a layer that only passes calls through. If a use case
  would just forward to a repository, check whether the use case has a
  real job (authorization, rules, audit) before creating it.

## Design principles

- **Explicit inputs and outputs.** Pass everything a function needs as
  parameters; return structured results.
- **No hidden global state.** Dependencies arrive through constructor
  or function parameters, wired in infrastructure.
- **Explicit failures.** Raise specific domain or application errors.
  Adapters translate infrastructure errors (timeouts, provider errors)
  into application errors, and the inbound adapter maps them to safe
  user-facing responses. Never swallow errors or return misleading
  success.
- **Small, composable pieces.** Several focused use cases and ports,
  not one object that does everything.

## Refactoring incrementally

1. Write the behaviour clearly in its use case first.
2. Notice real repetition or a real boundary.
3. Extract one piece, switch one caller, run the tests.
4. Switch the remaining callers.
5. Keep business rules in the domain and orchestration in the use case
   throughout.

## Anti-patterns

| Anti-pattern | Problem |
|---|---|
| God use case or service | One large object hides control flow and mixes concerns |
| Leaky adapter | Returns ORM or SDK objects into application or domain code |
| Framework in the domain | Domain imports FastAPI, an ORM or an SDK |
| Business decisions in adapters | Rules bypass the domain and become untestable |
| Cross-module reach-in | A module reads another module's tables or domain internals |
| `shared` as a dumping ground | Business logic placed there for convenience |
| Pass-through layers | Extra classes that add nothing but indirection |
| Port for everything | Interfaces around pure logic with no boundary to protect |
| Authorization in the LLM path | Permission decisions made anywhere other than the backend authorization rules |

## Example: approve a document

```python
# documents/domain/document.py: business rule, no I/O
class Document:
    def approve(self, approved_by: UserId) -> None:
        if self.status is not DocumentStatus.PENDING_APPROVAL:
            raise DocumentNotPendingApproval(self.id)
        self.status = DocumentStatus.APPROVED
        self.approved_by = approved_by


# documents/application/ports.py: what the use case needs
class DocumentRepository(Protocol):
    def get(self, document_id: DocumentId) -> Document: ...
    def save(self, document: Document) -> None: ...


# documents/application/approve_document.py: orchestration
class ApproveDocument:
    def __init__(self, documents: DocumentRepository,
                 authorization: AuthorizationPort, audit: AuditPort):
        self._documents = documents
        self._authorization = authorization
        self._audit = audit

    def execute(self, actor: UserId, document_id: DocumentId) -> ApprovalResult:
        self._authorization.require(actor, Permission.APPROVE_DOCUMENT)
        document = self._documents.get(document_id)
        document.approve(approved_by=actor)
        self._documents.save(document)
        self._audit.record(actor, "document.approved", document_id)
        return ApprovalResult(document_id=document.id, status=document.status)
```

- The rule ("only Pending Approval documents can be approved") lives in
  the domain.
- The use case coordinates; authorization and audit come from the
  modules that own them, through ports.
- An outbound adapter implements `DocumentRepository` with PostgreSQL;
  an inbound adapter exposes `ApproveDocument` as a FastAPI route;
  infrastructure wires them together.

## One-sentence summary

Pick the module, keep business rules in the domain, coordinate in
application use cases, cross technology and module boundaries through
ports, implement them in adapters, wire everything in infrastructure,
and add an abstraction only when a real boundary or real repetition
justifies it.
