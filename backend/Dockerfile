# `dev` is used by docker-compose.yml; the last stage by docker-compose.prod.yml.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

FROM base AS dev
COPY pyproject.toml ./
COPY app ./app
RUN pip install -e ".[dev]"
COPY . .
RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS build
RUN python -m venv /venv
COPY pyproject.toml ./
COPY app ./app
RUN /venv/bin/pip install ".[s3,redis]"

FROM base AS prod
COPY --from=build /venv /venv
COPY alembic.ini ./
COPY alembic ./alembic
RUN useradd --no-create-home --uid 10001 app && mkdir -p /data/media && chown app /data/media
USER app
ENV PATH="/venv/bin:$PATH"
EXPOSE 8000
# One process: the rate limits are counted in memory. Set REDIS_URL before adding --workers.
# "*" trusts X-Forwarded-For from any peer. That is safe only because no port is published: the
# one peer that can reach this container is the proxy (docker-compose.prod.yml).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
