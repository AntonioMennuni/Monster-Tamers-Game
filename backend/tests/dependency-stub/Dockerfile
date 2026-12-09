# Flask exposes the controlled HTTP responses used by component and integration tests.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
RUN apk upgrade --no-cache
WORKDIR /app
# Pin Flask and create an unprivileged user for the stub process.
RUN pip install --no-cache-dir Flask==3.1.3 \
    && addgroup -S app && adduser -S -G app app
COPY app.py .
USER app
# This is the container port; Compose controls whether the host can reach it.
EXPOSE 5000
# app.py starts the server and keeps test fixtures and call records in memory.
CMD ["python", "app.py"]
