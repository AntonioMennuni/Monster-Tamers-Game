# Contesto di build: radice del progetto, per includere i controlli comuni.
FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd
WORKDIR /app
COPY backend/auth/requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
COPY backend/auth/app.py backend/auth/db.py backend/auth/passwords.py backend/auth/manage.py backend/auth/password_policy.py ./
COPY backend/auth/common-passwords.txt backend/auth/SECLISTS-LICENSE.txt ./
COPY backend/common/ ./common/
USER app
EXPOSE 5000
CMD ["python", "-B", "app.py"]
