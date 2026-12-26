# This test stub uses Flask to provide deterministic dependency responses.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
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
