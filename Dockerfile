# classificador-receita — image for EasyPanel (Aid-Lab)
# Build: docker build -t classificador-receita .
# Run:   docker run --rm -p 8000:8000 --env-file .env classificador-receita
#
# Does not run manage.py runserver. Seeds are not loaded on start.

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_VERSION=2.2.1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_NO_INTERACTION=1 \
    PORT=8000

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "poetry==${POETRY_VERSION}"

COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root --no-ansi

COPY manage.py datapackage.yaml ./
COPY classificador ./classificador
COPY apps ./apps
COPY schemas ./schemas
COPY docs/assets ./docs/assets
COPY docker/entrypoint.sh /entrypoint.sh

RUN chmod +x /entrypoint.sh \
    && USE_SQLITE=1 \
       SECRET_KEY=build-only-collectstatic \
       DEBUG=0 \
       ALLOWED_HOSTS=localhost \
       python manage.py collectstatic --noinput

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
