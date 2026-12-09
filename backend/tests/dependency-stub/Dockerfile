# This test stub uses Flask to provide deterministic dependency responses.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
RUN apk upgrade --no-cache
WORKDIR /app
# Pin Flask and create a dedicated unprivileged runtime account.
RUN pip install --no-cache-dir Flask==3.1.3 \
    && addgroup -S app && adduser -S -G app app
COPY app.py .
USER app
# The service port is internal; the test Compose file controls any host publication.
EXPOSE 5000
# app.py serves test fixtures and keeps the dependency-call log in memory.
CMD ["python", "app.py"]
