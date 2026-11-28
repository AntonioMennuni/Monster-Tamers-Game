"""Auth possiede il proprio MySQL; nomi, hash e ruoli sono cifrati nel record."""
import hashlib
import hmac
import os
import time
from contextlib import contextmanager

import mysql.connector
from common import crypto
from common.secrets import read_secret


def connect():
    "Apre solo il database di Auth, con password da secret e verifica CA/hostname."
    return mysql.connector.connect(host=os.environ.get("DB_HOST", "mysql-auth"),
        database=os.environ.get("DB_NAME", "auth_db"), user=os.environ.get("DB_USER", "auth_app"),
        password=read_secret("DB_PASSWORD", "/run/secrets/db-password"), connection_timeout=5,
        ssl_ca=os.environ.get("DB_TLS_CA_FILE", "/run/secrets/mysql-ca.pem"),
        ssl_verify_cert=True, ssl_verify_identity=True)


@contextmanager
def transaction():
    "Conferma insieme le modifiche; in caso di errore annulla e chiude le risorse."
    connection = connect()
    cursor = connection.cursor(dictionary=True)
    try:
        yield cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def lookup_key(username):
    # L'indice e deterministico per cercare il nome senza salvarlo in chiaro.
    key = read_secret("LOOKUP_KEY", "/run/secrets/lookup-key").encode("ascii")
    return hmac.new(key, username.casefold().encode("utf-8"), hashlib.sha256).hexdigest()


def get_user(username):
    "Trova il nome tramite HMAC e decifra soltanto il record del proprietario atteso."
    with transaction() as cursor:
        cursor.execute("SELECT player_id,payload FROM accounts WHERE username_key=%s", (lookup_key(username),))
        row = cursor.fetchone()
    if row is None:
        return None
    return {"player_id": row["player_id"], **crypto.unseal(row["payload"], "account:" + row["player_id"])}


def create_user(player_id, username, password_hash, roles, display_name):
    "Cifra i dati prima dell'INSERT; il vincolo UNIQUE impedisce username duplicati."
    payload = crypto.seal({"username": username, "password_hash": password_hash,
                           "roles": roles, "display_name": display_name}, "account:" + player_id)
    with transaction() as cursor:
        cursor.execute("INSERT INTO accounts (player_id,username_key,payload) VALUES (%s,%s,%s)",
                       (player_id, lookup_key(username), payload))


def initialize():
    "Crea lo schema senza cancellare account e attende il MySQL durante l'avvio."
    for attempt in range(60):
        try:
            with transaction() as cursor:
                cursor.execute("""CREATE TABLE IF NOT EXISTS accounts (
                    player_id VARCHAR(80) PRIMARY KEY, username_key CHAR(64) NOT NULL UNIQUE,
                    payload TEXT NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB""")
            return
        except mysql.connector.Error:
            if attempt == 59:
                raise
            time.sleep(2)
