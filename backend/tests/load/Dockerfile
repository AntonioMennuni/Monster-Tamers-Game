FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd
RUN apk upgrade --no-cache
WORKDIR /app
COPY prepare_players.py .
RUN addgroup -S app \
    && adduser -S -G app app \
    && mkdir -p /fixtures \
    && chown app:app /fixtures
USER app
ENTRYPOINT ["python", "-B", "prepare_players.py"]
