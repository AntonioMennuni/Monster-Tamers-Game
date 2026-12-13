# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7
WORKDIR /app
# Install dependencies used by collection persistence and downstream HTTP calls.
COPY backend/us06/requirements.txt .
# Apply OS updates, install Python packages, and create the unprivileged service account.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy the API, database adapter, collection rules, and idempotent effect handlers.
COPY backend/us06/app.py backend/us06/db.py backend/us06/rules.py backend/us06/effects.py ./
# Include shared security, encryption, TLS, and audit helpers.
COPY backend/common/ ./common/
# Keep US-06 reachable only from the private Docker network.
USER app
EXPOSE 5000
# Start the service with Python bytecode generation disabled.
CMD ["python", "-B", "app.py"]
