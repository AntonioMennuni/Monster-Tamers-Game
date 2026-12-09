# Build context is the project root so the image can include shared security helpers.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
WORKDIR /app
# Install only Auth's Python dependencies, then create its non-root runtime user.
COPY backend/auth/requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy Auth code, its password blocklist/license, and shared security helpers.
COPY backend/auth/app.py backend/auth/db.py backend/auth/passwords.py backend/auth/manage.py backend/auth/password_policy.py ./
COPY backend/auth/common-passwords.txt backend/auth/SECLISTS-LICENSE.txt ./
COPY backend/common/ ./common/
USER app
EXPOSE 5000
CMD ["python", "-B", "app.py"]
