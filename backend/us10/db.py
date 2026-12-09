# US-10 owns its catalog database and enforces verified TLS for database connections.
from common import crypto
from common.secrets import read_secret
import os
import time

import mysql.connector


def connect():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        database=os.environ.get("DB_NAME", "us10_db"),
        user=os.environ.get("DB_USER", "us10_app"),
        password=read_secret("DB_PASSWORD", "/run/secrets/db-password"),
        connection_timeout=5,
        ssl_ca=os.environ.get("DB_TLS_CA_FILE", "/run/secrets/mysql-ca.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True,
    )


def wait_for_database(attempts=30, delay=2):
    last_error = None
    for attempt in range(attempts):
        try:
            connection = connect()
            connection.close()
            return
        except mysql.connector.Error as exc:
            last_error = exc
            print(f"Waiting for MySQL ({attempt + 1}/{attempts}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("MySQL did not become available") from last_error
