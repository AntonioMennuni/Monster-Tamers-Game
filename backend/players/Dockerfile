# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
WORKDIR /app
# Install dependencies used by the Players service.
COPY backend/players/requirements.txt .
# Apply OS updates, install Python packages, and create the unprivileged service account.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy the HTTP adapter, database access layer, and player-domain rules.
COPY backend/players/app.py backend/players/db.py backend/players/rules.py ./
# Include shared request validation, JWT, encryption, and audit helpers.
COPY backend/common/ ./common/
# The service port is available to backend containers, not published on the host.
USER app
EXPOSE 5000
# Start the service with Python bytecode generation disabled.
CMD ["python", "-B", "app.py"]
