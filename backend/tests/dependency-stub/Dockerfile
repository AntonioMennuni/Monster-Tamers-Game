# This test stub uses Flask to provide deterministic dependency responses.
FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7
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
