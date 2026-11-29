FROM python:3.13-slim

# security update not yet in the base image: CVE-2026-124851 (DSA-6657-1).
# Upgrades only this already-installed package from trixie-security; a
# no-op once the base image ships the fix
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade libzstd1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# psycopg[binary] ships its own libpq, so no extra apt packages are installed.

COPY pyproject.toml .
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini .

# Install the app, then remove pip/setuptools/wheel: the app never needs them
# at runtime, and they carry their own (vendored) vulnerable packages.
RUN pip install --no-cache-dir . \
    && pip uninstall -y pip setuptools wheel \
    && useradd --create-home --uid 10001 appuser \
    && install -d -o appuser -g appuser -m 700 /var/nexaknow/documents

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "src"]
