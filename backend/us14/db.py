# Database access for player teams and encounter records owned by US-14.
# US-14 owns team and encounter snapshots; it does not access other services' databases.
from common import crypto
from common.secrets import read_secret
import hashlib
import json
import os
import time
from contextlib import contextmanager

import mysql.connector


class Busy(Exception):
    pass


def connect():
    # Read credentials from mounted secrets and require verified TLS for database traffic.
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        database=os.environ.get("DB_NAME", "us14_db"),
        user=os.environ.get("DB_USER", "us14_app"),
        password=read_secret("DB_PASSWORD", "/run/secrets/db-password"),
        connection_timeout=5, autocommit=True,
        ssl_ca=os.environ.get("DB_TLS_CA_FILE", "/run/secrets/mysql-ca.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True,
    )


@contextmanager
def session(player_id=None):
    connection = connect()
    cursor = connection.cursor(dictionary=True)
    # Hash the player identifier so the advisory-lock name stays within MySQL's length limit.
    lock = "encounter:" + hashlib.sha256(player_id.casefold().encode()).hexdigest()[:48] if player_id else None
    acquired = False
    try:
        if lock:
            # A connection-scoped lock survives local commits, but is released on crashes.
            # This serializes team changes and encounter effects across service replicas.
            cursor.execute("SELECT GET_LOCK(%s,0) AS acquired", (lock,))
            acquired = cursor.fetchone()["acquired"] == 1
            if not acquired:
                raise Busy()
        yield cursor
    finally:
        if acquired:
            cursor.execute("SELECT RELEASE_LOCK(%s)", (lock,))
            cursor.fetchone()
        # Always release local resources, including when a request fails or the lock is busy.
        cursor.close()
        connection.close()


def save(cursor, encounter):
    # Bind the encrypted payload to its encounter ID to prevent ciphertext from being swapped.
    cursor.execute("UPDATE encounters SET payload=%s,status=%s WHERE encounter_id=%s",
                   (crypto.seal_json(encounter, "encounter:" + encounter["encounter_id"]), encounter["status"], encounter["encounter_id"]))


def decode(row):
    if row is None:
        return None
    value = crypto.unseal_json(row["payload"], "encounter:" + row["encounter_id"])
    # Changing only the player_id column must not move history between players.
    if value.get("player_id") != row["player_id"] or value.get("encounter_id") != row["encounter_id"]:
        raise crypto.CorruptData("Encounter ownership metadata was changed")
    return value


def pending(cursor, player_id):
    # Return the oldest unfinished encounter so retries resume the same operation.
    cursor.execute("SELECT encounter_id,player_id,payload FROM encounters WHERE player_id=%s AND status='pending' ORDER BY created_at LIMIT 1", (player_id,))
    return decode(cursor.fetchone())


def initialize():
    # Database containers may become healthy after the application starts; retry briefly.
    for attempt in range(60):
        try:
            with session() as cursor:
                # Keep team membership separate from encounter snapshots and index common lookups.
                cursor.execute("""CREATE TABLE IF NOT EXISTS teams (
                    player_id VARCHAR(80) PRIMARY KEY, monster_ids JSON NOT NULL
                ) ENGINE=InnoDB""")
                cursor.execute("""CREATE TABLE IF NOT EXISTS encounters (
                    encounter_id VARCHAR(80) PRIMARY KEY, player_id VARCHAR(80) NOT NULL,
                    request_id VARCHAR(80) NOT NULL, status VARCHAR(16) NOT NULL,
                    payload JSON NOT NULL, created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
                    UNIQUE KEY uq_player_request (player_id,request_id),
                    KEY ix_history (player_id,created_at), KEY ix_pending (player_id,status)
                ) ENGINE=InnoDB""")
                # Migrate existing records without deleting any progress.
                cursor.execute("SELECT player_id,monster_ids FROM teams")
                for row in cursor.fetchall():
                    value = json.loads(row["monster_ids"])
                    if not isinstance(value, str) or not value.startswith(crypto.PREFIX):
                        cursor.execute("UPDATE teams SET monster_ids=%s WHERE player_id=%s",
                            (crypto.seal_json(value, "team:" + row["player_id"]), row["player_id"]))
                cursor.execute("SELECT encounter_id,player_id,payload FROM encounters")
                for row in cursor.fetchall():
                    value = json.loads(row["payload"])
                    if not isinstance(value, str) or not value.startswith(crypto.PREFIX):
                        cursor.execute("UPDATE encounters SET payload=%s WHERE encounter_id=%s",
                            (crypto.seal_json(value, "encounter:" + row["encounter_id"]), row["encounter_id"]))
            return
        except mysql.connector.Error:
            if attempt == 59:
                raise
            time.sleep(2)
