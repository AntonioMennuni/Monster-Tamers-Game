# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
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
