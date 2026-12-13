# Build context is the repository root so this image can copy the shared backend modules.
FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7
WORKDIR /app
# Install Auth-specific dependencies in the image.
COPY backend/auth/requirements.txt .
# Patch the base image, install packages, and create the non-root runtime account.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
# Copy the service modules and its local password-policy data and license.
COPY backend/auth/app.py backend/auth/db.py backend/auth/passwords.py backend/auth/manage.py backend/auth/password_policy.py ./
COPY backend/auth/common-passwords.txt backend/auth/SECLISTS-LICENSE.txt ./
# Include shared JWT, TLS, encryption, audit, and secret helpers.
COPY backend/common/ ./common/
# Auth listens only on the private Docker service network.
USER app
EXPOSE 5000
# Run the authentication service without writing Python bytecode.
CMD ["python", "-B", "app.py"]
