# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
WORKDIR /app
# Install the dependencies required for encounter orchestration and HTTPS calls.
COPY backend/us14/requirements.txt .
# Apply OS updates, install Python packages, and create the unprivileged service account.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy the encounter API, database adapter, and pure game rules.
COPY backend/us14/app.py backend/us14/db.py backend/us14/rules.py ./
# Include shared request validation, JWT, encryption, TLS, and audit helpers.
COPY backend/common/ ./common/
# Expose US-14 only on the private Docker network.
USER app
EXPOSE 5000
# Start the service with Python bytecode generation disabled.
CMD ["python", "-B", "app.py"]
