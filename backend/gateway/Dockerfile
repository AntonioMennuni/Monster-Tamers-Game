# Build context is the project root so the image can include shared security helpers.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
WORKDIR /app
# Install the Gateway dependencies and create its non-root runtime user.
COPY backend/gateway/requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Add Gateway code and shared security helpers; publish only its internal port.
COPY backend/gateway/app.py ./
COPY backend/common/ ./common/
USER app
EXPOSE 8000
CMD ["python", "-B", "app.py"]
