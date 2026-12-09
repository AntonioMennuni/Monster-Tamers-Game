# Build context is the project root so the image can include shared security helpers.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
WORKDIR /app
# Install Players dependencies and create a dedicated non-root runtime user.
COPY backend/players/requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy only Players-owned code and shared security helpers into the image.
COPY backend/players/app.py backend/players/db.py backend/players/rules.py ./
COPY backend/common/ ./common/
USER app
EXPOSE 5000
CMD ["python", "-B", "app.py"]
