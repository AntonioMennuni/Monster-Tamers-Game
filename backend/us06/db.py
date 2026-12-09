# Database connection and query helpers for US-06's private collection database.
from common import crypto
from common.secrets import read_secret
# Read database configuration from the environment and provide retry delays.
import os
import time

# MySQL Connector/Python provides the database client used by this service.
import mysql.connector


def connect():
    # Open a connection to US-06's dedicated MySQL database. In Docker Compose,
    # DB_HOST is the database service name on the private US-06 data network.
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        database=os.environ.get("DB_NAME", "us06_db"),
        user=os.environ.get("DB_USER", "us06_app"),
        password=read_secret("DB_PASSWORD", "/run/secrets/db-password"),
        connection_timeout=5,
        ssl_ca=os.environ.get("DB_TLS_CA_FILE", "/run/secrets/mysql-ca.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True,
    )


def wait_for_database(attempts=30, delay=2):
    # Retry the connection during container startup because MySQL may still
    # be initializing. Raise an error after all attempts have failed.
    last_error = None
    for attempt in range(attempts):
        try:
            # A successful connection confirms that MySQL is ready; close it
            # immediately because callers create their own connections.
            connection = connect()
            connection.close()
            return
        except mysql.connector.Error as exc:
            # Keep the latest connector error for the final exception and log
            # which retry is currently taking place.
            last_error = exc
            print(f"Waiting for MySQL ({attempt + 1}/{attempts}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("MySQL did not become available") from last_error


def initialize_schema():
    # US-06 owns these tables in its own database. The collection table records
    # that a player has been initialized; player_monsters stores the owned
    # monster data and a snapshot of its catalog image URL.
    statements = [
        """CREATE TABLE IF NOT EXISTS player_collections (
            player_id VARCHAR(80) PRIMARY KEY,
            initialized_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
        """CREATE TABLE IF NOT EXISTS player_monsters (
            player_id VARCHAR(80) NOT NULL,
            monster_id VARCHAR(100) NOT NULL,
            name VARCHAR(120) NOT NULL,
            rarity ENUM('comune', 'raro', 'epico') NOT NULL,
            forza INT NOT NULL,
            salute INT NOT NULL,
            velocita INT NOT NULL,
            resistenza INT NOT NULL,
            image_url VARCHAR(500) NOT NULL,
            acquired_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (player_id, monster_id),
            CONSTRAINT fk_player_monsters_collection
                FOREIGN KEY (player_id) REFERENCES player_collections(player_id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    ]
    statements.append("""CREATE TABLE IF NOT EXISTS effect_receipts (
        player_id VARCHAR(80) NOT NULL, operation_id VARCHAR(180) NOT NULL,
        fingerprint CHAR(64) NOT NULL, response_json JSON NOT NULL, http_status INT NOT NULL,
        PRIMARY KEY (player_id, operation_id),
        FOREIGN KEY (player_id) REFERENCES player_collections(player_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
    # Additive schema initialization preserves existing collections and volumes.
    connection = connect()
    try:
        cursor = connection.cursor()
        for statement in statements:
            cursor.execute(statement)
        cursor.execute("SELECT player_id,operation_id,response_json FROM effect_receipts")
        import json
        for player_id, operation_id, raw in cursor.fetchall():
            value = json.loads(raw)
            if not isinstance(value, str) or not value.startswith(crypto.PREFIX):
                cursor.execute("UPDATE effect_receipts SET response_json=%s WHERE player_id=%s AND operation_id=%s",
                    (crypto.seal_json(value, "receipt:" + player_id + ":" + operation_id), player_id, operation_id))
        # Commit the schema changes, then close cursor and connection.
        connection.commit()
        cursor.close()
    finally:
        connection.close()
