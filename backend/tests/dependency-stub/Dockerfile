# Lo stub usa Flask per esporre le risposte HTTP controllate dai test.
FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd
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
