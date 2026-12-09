# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
# Keep application files and installed dependencies under a dedicated working directory.
WORKDIR /app
# Install only the dependencies required by the Gateway.
COPY backend/gateway/requirements.txt .
# Apply available Alpine security updates, install dependencies, and create an unprivileged user.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy the Gateway entry point and shared authentication/security helpers.
COPY backend/gateway/app.py ./
COPY backend/common/ ./common/
# Run without root privileges; the exposed port is internal to the container network.
USER app
EXPOSE 8000
# Start Flask with bytecode generation disabled for an immutable runtime filesystem.
CMD ["python", "-B", "app.py"]
