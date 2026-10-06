# 0004. Local development database

- **Status:** Accepted
- **Date:** 2026-10-05

## Context

The backend uses PostgreSQL with pgvector (specification decision 53).
Migrations and repositories must be tested against a real PostgreSQL
(specification section 30), and every developer needs the same database
version. Credentials must stay out of source code.

## Decision

- Run PostgreSQL with pgvector locally through Docker Compose
  (`compose.yaml` at the repository root), using the
  `pgvector/pgvector:pg17` image.
- One container holds two databases: `nexaknow` for development and
  `nexaknow_test` for automated tests. Tests may create and drop tables
  in the test database only.
- Credentials and connection URLs come from an untracked `.env` file,
  based on the committed `.env.example`. The backend reads
  `DATABASE_URL` and tests read `TEST_DATABASE_URL`.
- The database port is bound to `127.0.0.1` only.
- The pgvector extension is available in the image; enabling it
  (`CREATE EXTENSION vector`) is done by a migration when a module first
  needs it.

## Consequences

- Developers need Docker installed.
- Starting and stopping the database is `docker compose up -d` and
  `docker compose down`; data persists in a Docker volume until it is
  removed with `docker compose down -v`.
- The test database is created only when the volume is first created.

## Alternatives considered

- **PostgreSQL installed directly on each machine:** no Docker needed,
  but versions drift and pgvector must be built or installed separately
  on Windows.
- **A hosted PostgreSQL service:** no local setup, but development data
  and credentials would live outside the developer's machine.
