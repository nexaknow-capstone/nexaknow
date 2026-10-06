---
name: testing
description: Plan, write and run backend tests for the Secure Enterprise AI Copilot with pytest — unit, integration, API, security/RBAC, RAG, AI-boundary and migration tests — aligned with the module-first architecture. Use whenever implementing or changing backend behaviour, and when deciding which tests a change needs.
---

# Testing

Testing is part of implementation, not a step added afterwards
(AGENTS.md, Testing and Quality). This skill applies that rule and the
specification's Testing Strategy (spec 30) to the Python/FastAPI
backend using **pytest**. It does not add new requirements.

## 1. Principles

- **Test behaviour and requirements, not implementation details.** A
  test should fail when the behaviour breaks, not when code is
  refactored. Name tests after the behaviour:
  `test_manager_cannot_approve_document`.
- **Every test protects against a realistic failure.** When it is not
  obvious, say which behaviour the test protects. Do not write tests to
  raise counts or coverage.
- **Deterministic.** No dependence on time, randomness, network, test
  order or live AI responses. Control them through inputs or fakes.
- **No brittle or redundant tests.** Do not assert on private
  attributes, call order that does not matter, or exact wording that is
  not a requirement. Do not test the same behaviour at several levels
  without a reason.
- **Run the closest relevant tests after each meaningful step**, for
  example `pytest backend/tests/documents -k approve`, before moving
  on. Run the wider suite before opening a PR.

## Choosing tests for a change

| Change | Tests |
|---|---|
| Domain rule | Unit |
| Use case | Unit, with fakes for its ports |
| Repository or outbound adapter | Integration against PostgreSQL / pgvector |
| API endpoint | API tests, including auth and validation |
| Authentication, authorization, RBAC, access policies | Security tests (always explicit) |
| Retrieval, permission filtering, sources | RAG tests |
| Prompts, model or provider behaviour | AI boundary tests (and evaluation where required) |
| Schema or migration | Migration tests |

## 2. Unit tests

Scope: domain entities, value objects, domain services, pure functions
and application use cases.

- **Domain**: plain Python, no fakes needed. Test rules directly:
  state transitions, explicit deny overriding broader access, version
  policy inheritance.
- **Use cases**: replace ports with simple in-memory fakes. Assert on
  the outcome: the returned result, the state saved through the
  repository fake, the audit event recorded, the error raised.
- No database, network, FastAPI or SDK in unit tests. If a unit test
  needs one, the code under test is probably in the wrong layer (see
  `code-structure`).

## 3. Integration tests

Scope: outbound adapters against the real technology they wrap.

- Repositories run against **PostgreSQL with pgvector**, not a
  substitute database, because the behaviour under test (queries,
  constraints, vector and full-text search) is PostgreSQL behaviour.
- Each test starts from a known state and does not depend on other
  tests' data.
- Test the adapter's contract: what the port promises (save and load,
  filtering, ordering, not-found behaviour), including permission
  filters applied in queries.
- External services (OpenAI, Clerk, malware scanner, KMS) are tested at
  their adapter boundary with recorded or faked responses, not live
  calls, unless a test is explicitly marked as a live check.

## 4. API tests

Scope: FastAPI inbound adapters, using FastAPI's test client.

- **Request validation**: invalid, missing, oversized or wrongly typed
  input is rejected by the backend.
- **Response behaviour**: correct status codes, the standardized error
  format (spec 21), only the minimum required data in responses, and no
  internal details or stack traces in errors.
- **Authentication**: unauthenticated requests are rejected.
- **Authorization**: each protected endpoint denies a user without
  permission. Every protected operation needs at least one denial test.
- Use cases can be replaced with fakes when the test is about the HTTP
  layer only; use the real wiring when the test is about the whole
  path.

## 5. Security and RBAC tests

Security and authorization behaviour must have explicit tests
(AGENTS.md). Check the `security-review` skill for the full criteria.

- **Unauthorized access**: anonymous users, wrong roles and
  out-of-scope Managers are denied, and the attempt is audited when the
  spec requires it (decisions 25, 26).
- **Role permissions**: Super Admin, Manager and Employee capabilities
  match the spec roles table.
- **Resource and document permissions**: department, specific-user,
  document and section policies; **explicit deny overrides broader
  access**; restricted documents are never listed or returned.
- **Backend enforcement**: call the backend directly, bypassing any UI.
  A hidden button or disabled form is never evidence of authorization.
- Test both sides: the allowed case succeeds and the denied case fails.
  A test suite with only "allowed" cases does not prove access control.

## 6. RAG tests

- **Permission filtering happens before retrieval**: seed authorized
  and unauthorized content that both match the query; assert that only
  authorized chunks are returned by retrieval itself, not filtered
  afterwards.
- **Retrieval behaviour**: hybrid search returns the expected chunks
  for known queries; below-threshold results do not produce a factual
  answer (decision 45).
- **Source attribution**: every answer carries its sources, and the
  sources are the chunks actually used.
- **No unauthorized content reaches the LLM**: capture the context sent
  to the LLM port (with a fake) and assert it contains only authorized
  content.
- **Insufficient evidence**: the system says so instead of answering
  (spec 8).

## 7. AI-related tests

- Test the **deterministic boundaries** around the model: prompt
  construction, separation of instructions from retrieved content
  (prompt-injection protection), context and token limits, response
  parsing, source handling, retries, timeouts and safe errors.
- Do not make ordinary tests depend on live model responses. Use a fake
  at the LLM, embedding and reranker ports that returns fixed outputs.
- Quality of real model behaviour (grounding, source correctness,
  refusal on insufficient evidence, permission enforcement) is covered
  by **RAG/AI evaluation tests** (spec 30), kept separate from the fast
  test suite.

## 8. Database and migration tests

Migrations are code and require testing and review (AGENTS.md).

- Each migration applies cleanly to an empty database and to the
  previous schema.
- **Constraints** hold: required fields, uniqueness, foreign keys.
- **Data integrity**: existing data survives the migration with the
  expected values.
- Potentially destructive migrations require manual approval before
  production (decision 97); call this out in the PR.

## 9. Test organization

Tests live under `backend/tests/` (spec 35) and mirror the module-first
layout, so each module's tests sit with its behaviour:

```
backend/tests/
├── documents/
│   ├── test_document.py              # domain rules
│   ├── test_approve_document.py      # use case
│   ├── test_document_repository.py   # integration
│   └── test_documents_api.py         # API
├── identity_access/
├── knowledge_rag/
└── ...
```

- Shared fixtures go in `conftest.py` at the narrowest level that needs
  them.
- Fakes for a module's ports live with that module's tests.
- Use pytest markers to separate slow suites (for example integration
  and evaluation) only when there is a real need to run them
  separately.
- Do not build test frameworks, base classes or helper layers before
  real repetition justifies them.

## 10. Learning integration

Follow the `developer-learning` skill while testing:

- Explain each important test to Martin: what behaviour it protects and
  why it is at this level (unit, integration, API).
- Explain what each important assertion verifies.
- Explain new testing concepts when they first appear (fixtures, fakes
  vs mocks, parametrization, test isolation) instead of assuming prior
  knowledge.
- Follow the incremental implementation rule: write and explain tests
  in small parts alongside the code they verify.
