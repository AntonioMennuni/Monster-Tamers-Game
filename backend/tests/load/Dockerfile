# This helper prepares load-test players through the Gateway and writes shared fixtures.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
RUN apk upgrade --no-cache
WORKDIR /app
# Copy the fixture preparation script and grant its non-root user access to output.
COPY prepare_players.py .
RUN addgroup -S app \
    && adduser -S -G app app \
    && mkdir -p /fixtures \
    && chown app:app /fixtures
USER app
ENTRYPOINT ["python", "-B", "prepare_players.py"]
