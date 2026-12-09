# Build context is the project root so the image can include shared security helpers.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
WORKDIR /app
# Install US-10 dependencies and create its non-root runtime user.
COPY backend/us10/requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Add catalog logic, artwork, shared helpers, and the authoritative monster list.
COPY backend/us10/app.py backend/us10/db.py backend/us10/catalog.py backend/us10/football_art.py ./
COPY backend/us10/club-identities.json ./
COPY backend/us10/portraits/ ./portraits/
COPY backend/common/ ./common/
COPY docs/monsters.txt ./monsters.txt
USER app
EXPOSE 5000
CMD ["python", "-B", "app.py"]
