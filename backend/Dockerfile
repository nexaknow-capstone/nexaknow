FROM python:3.13-slim

WORKDIR /app

# psycopg[binary] ships its own libpq, so no apt packages are needed.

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
