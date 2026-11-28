# Contesto di build: radice del progetto, per includere i controlli comuni.
FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd
WORKDIR /app
COPY backend/us06/requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S app && adduser -S -G app app
COPY backend/us06/app.py backend/us06/db.py backend/us06/rules.py backend/us06/effects.py ./
COPY backend/common/ ./common/
USER app
EXPOSE 5000
CMD ["python", "-B", "app.py"]
