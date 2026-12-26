# Build context is the repository root so this image can copy shared modules and catalog data.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
WORKDIR /app
# Install dependencies used by catalog parsing and database access.
COPY backend/us10/requirements.txt .
# Apply OS updates, install Python packages, and create the unprivileged service account.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy the API, database adapter, catalog parser, and local portrait renderer.
COPY backend/us10/app.py backend/us10/db.py backend/us10/catalog.py backend/us10/football_art.py ./
COPY backend/us10/club-identities.json ./
COPY backend/us10/portraits/ ./portraits/
COPY backend/common/ ./common/
# Bundle the source catalog and local portrait assets; no runtime download is required.
COPY docs/monsters.txt ./monsters.txt
# Expose US-10 only on the private Docker network.
USER app
EXPOSE 5000
# Start the service with Python bytecode generation disabled.
CMD ["python", "-B", "app.py"]
