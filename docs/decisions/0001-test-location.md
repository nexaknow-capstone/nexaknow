# 0001. Test location

- **Status:** Accepted
- **Date:** 2026-10-01

## Context

The Master Product Specification requires backend unit, integration,
API, authorization/security, RAG/AI evaluation and migration tests
(section 30). Its repository structure (section 35) places backend
tests in a single `backend/tests/` directory, separate from the
application code.

The backend is a modular monolith organized module-first: each business
module has its own directory under `backend/src/app/`. Tests need a
location that keeps them separate from production code and makes it
clear which module's behaviour each test verifies.

## Decision

Tests are located under `backend/tests/<module>/`, separate from
production code, and organized by backend module:

```
backend/
├── src/app/<module>/      # production code
└── tests/<module>/        # tests for that module
```

## Consequences

- Production code and test code stay separate, so tests are never
  packaged or deployed with the application.
- Each module's tests are grouped together, mirroring the module
  structure in `backend/src/app/`.
- A new backend module gets a matching directory under `backend/tests/`.
- Tests import the application from `backend/src/`, so the test tooling
  must be configured to find it when the backend is set up.

## Alternatives considered

- **Tests inside each module** (for example
  `backend/src/app/documents/tests/`): keeps tests next to the code, but
  mixes test code into the production source tree.
- **A single flat `backend/tests/` directory**: simpler at first, but
  loses the link between tests and modules as the codebase grows.
