FROM python:3.14-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_NO_INTERACTION=1

WORKDIR /app

RUN pip install --no-cache-dir poetry==2.5.1

COPY pyproject.toml poetry.lock ./

RUN poetry install --only main --no-root --no-interaction --no-ansi

COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app:app --app-dir src --host 0.0.0.0 --port 8000"]

FROM runtime AS tests

USER root

RUN poetry install --with dev --no-root --no-interaction --no-ansi

COPY --chown=appuser:appuser tests/ ./tests/

USER appuser
