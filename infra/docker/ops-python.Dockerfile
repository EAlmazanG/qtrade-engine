FROM python:3.12-slim
ARG QTRADE_VERSION=development
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 QTRADE_VERSION=${QTRADE_VERSION}
ENV PYTHONPATH=/opt/qtrade/engine:/opt/qtrade/adapters:/opt/qtrade/runner:/opt/qtrade/ops-api
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates openssl \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 10001 -g 10001 /data /paper
COPY packages/engine/qtrade_engine /opt/qtrade/engine/qtrade_engine
COPY packages/adapters/qtrade_adapters /opt/qtrade/adapters/qtrade_adapters
COPY apps/runner/qtrade_runner /opt/qtrade/runner/qtrade_runner
COPY apps/ops-api/qtrade_ops /opt/qtrade/ops-api/qtrade_ops
USER 10001:10001
CMD ["python", "-m", "qtrade_ops.server"]
