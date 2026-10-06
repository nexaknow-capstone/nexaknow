# 0002. Database access stack

- **Status:** Accepted
- **Date:** 2026-10-05

## Context

The Master Product Specification fixes PostgreSQL with pgvector as the
database (sections 7, 25, decision 53) and requires migrations to be
treated as code that is tested, reviewed and approved (section 27,
decisions 96–97). AGENTS.md forbids ORM libraries in domain code.

The specification does not name an ORM, a database driver or a
migration tool. These choices shape every persistence file, so they are
recorded here before the first persistence code.

## Decision

- **ORM:** SQLAlchemy 2.x.
- **Driver:** psycopg 3, used synchronously to start with.
- **Migrations:** Alembic.
- **Location:** ORM models, mapping functions and, later, repositories
  live in each module's `adapters/outbound/persistence/`. Database
  engine, session and configuration setup live in `infrastructure/`.
  This follows specification section 23 and the `code-structure` skill.
- **Shared declarative base:** all ORM models inherit from one `Base` in
  `app/shared/infrastructure/database.py`, so every table belongs to the
  same metadata that Alembic will use.

## Consequences

- Domain classes stay plain Python. Each module maps between its domain
  objects and its ORM models with explicit mapping functions.
- SQLAlchemy supports pgvector through the `pgvector` package when
  Knowledge / RAG needs it.
- Synchronous access is simpler to learn and test. Asynchronous access
  can be introduced later where a real need appears; that would be a new
  decision.
- No table reaches a real database until its Alembic migration exists
  and is tested.

## Alternatives considered

- **SQLModel:** combines ORM and Pydantic models in one class, which
  works against keeping the domain separate from persistence.
- **No ORM (plain SQL with psycopg):** maximum control, but more manual
  mapping and query code for every module.
- **asyncpg / async SQLAlchemy:** better for high concurrency, but adds
  complexity before there is a measured need.
