# La preparazione usa soltanto la libreria standard di Python per inviare HTTP.
FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd
RUN apk upgrade --no-cache
WORKDIR /app
COPY prepare.py .
# Non serve installare Flask, driver MySQL o pacchetti del codice applicativo.
RUN addgroup -S app && adduser -S -G app app
USER app
ENTRYPOINT ["python", "-B", "prepare.py"]
