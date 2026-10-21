# Local database migration

How to apply pending Alembic migrations to the local development database
`nexaknow` safely. Migrations are high-risk changes (AGENTS.md): run them
only with the developer's explicit approval, and never print database
URLs, passwords or keys while doing so.

Tests use the separate `nexaknow_test` database and migrate it
themselves; this runbook is never needed for it.

Commands below are for Git Bash, from the repository root, with the
`postgres` service from `compose.yaml` running.

## 1. Confirm the target

Alembic reads `DATABASE_URL` from the repository-root `.env`. Check where
it points, showing only host, port and database name:

    cd backend
    ../.venv/Scripts/python -c "import sys; sys.path.insert(0, 'src'); from app.shared.infrastructure.config import get_database_url; from sqlalchemy.engine import make_url; u = make_url(get_database_url()); print(u.host, u.port, u.database)"

Expected: `127.0.0.1 5432 nexaknow`. Stop if it says `nexaknow_test` or
anything else.

## 2. Check what is pending

    ../.venv/Scripts/python -m alembic current
    ../.venv/Scripts/python -m alembic heads
    ../.venv/Scripts/python -m alembic upgrade <current>:head --sql

The last command only prints the SQL a migration would run, without
connecting. Record the row counts of the existing tables now, to compare
afterwards.

## 3. Back up

Keep backups outside the repository and outside OneDrive: they contain
the `users` table (Clerk user ids, roles, departments). `pg_dump` takes
the PostgreSQL user from inside the container, so no credential appears
in the command.

    cd ..
    mkdir -p "$LOCALAPPDATA/NexaKnow/backups"
    docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d nexaknow --format=custom' > "$LOCALAPPDATA/NexaKnow/backups/nexaknow-before-<revision>-$(date +%Y%m%d-%H%M%S).dump"

Check that the command succeeded and the file is larger than zero bytes.

## 4. Verify the backup

    docker compose exec -T postgres pg_restore --list < "<backup file>"

It must finish without errors and list every existing table with its
`TABLE DATA`. Do not continue if it does not.

## 5. Migrate (approved only)

    cd backend
    ../.venv/Scripts/python -m alembic upgrade head

If it fails, keep the error output for diagnosis. Do not run `downgrade`:
it drops the migration's tables and their data, and needs its own
approval. To recover, restore the backup into a new, empty database first
and compare it, as `docs/learning/restore-drill.md` describes for the
pilot server.

## 6. Verify the result

- `alembic current` shows the new head.
- The new tables exist, with the expected columns and constraints.
- The row counts of the existing tables match step 2.
- The affected screens or endpoints answer without errors.

## Frontend tooling requirement

The frontend's test tools (`jsdom` and `undici`) need **Node.js 22.22.2
or later** in the Node 22 line, as used by CI and the frontend Docker
image. Older Node 22 releases fail before running any test. Check with
`node -v`; on Windows, `winget upgrade --id OpenJS.NodeJS.22 --exact`
updates an installation made with the official installer.
