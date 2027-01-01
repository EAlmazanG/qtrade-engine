FROM python:3.15-slim AS build
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir uv
WORKDIR /workspace/apps/research-api
COPY apps/research-api ./
RUN uv sync --locked --no-dev --no-editable

FROM python:3.15-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/opt/qtrade/engine:/opt/qtrade/adapters:/opt/qtrade/research
WORKDIR /data
COPY --from=build /opt/venv /opt/venv
COPY --from=build /workspace/apps/research-api/alembic.ini /opt/qtrade-api/alembic.ini
COPY --from=build /workspace/apps/research-api/alembic /opt/qtrade-api/alembic
COPY packages/engine/qtrade_engine /opt/qtrade/engine/qtrade_engine
COPY packages/adapters/qtrade_adapters /opt/qtrade/adapters/qtrade_adapters
COPY packages/research/qtrade_research /opt/qtrade/research/qtrade_research
RUN chown 10001:10001 /data
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "/opt/venv/bin/alembic -c /opt/qtrade-api/alembic.ini upgrade head && exec /opt/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000"]
