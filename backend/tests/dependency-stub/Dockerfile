# Lo stub usa Flask per esporre le risposte HTTP controllate dai test.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
RUN apk upgrade --no-cache
WORKDIR /app
# Fissiamo la versione di Flask e creiamo un utente ordinario per il processo.
RUN pip install --no-cache-dir Flask==3.1.3 \
    && addgroup -S app && adduser -S -G app app
COPY app.py .
USER app
# Porta interna: il Compose assegna la porta raggiungibile dal computer.
EXPOSE 5000
# app.py avvia il server e mantiene fixture e registro delle chiamate in memoria.
CMD ["python", "app.py"]
