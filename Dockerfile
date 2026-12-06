FROM python:3.13-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    ACORN_CONFIG_PATH=/app/config.example.json \
    ACORN_STATE_PATH=/data/state.json

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 acorn \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /app acorn \
    && mkdir /data \
    && chown 10001:10001 /data

WORKDIR /app
COPY --chown=10001:10001 care.py configuration.py inline_ui.py migrate.py service.py storage.py treatments.py nutrition_plan.py telegram_api.py gateway.py gateway_client.py gateway_seed.py config.example.json nutrition-plan-2026-11.json nutrition-plan-2026-12.json nutrition-plan-2026-12-r2.json ./
COPY --chown=10001:10001 greenwich/ ./greenwich/
USER 10001:10001
EXPOSE 8080
STOPSIGNAL SIGTERM
CMD ["python3", "service.py"]
