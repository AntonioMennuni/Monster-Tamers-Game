# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7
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
