FROM python:3.13-slim

WORKDIR /app

# psycopg[binary] ships its own libpq, so no apt packages are needed.

COPY pyproject.toml .
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini .

RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 appuser

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "src"]
