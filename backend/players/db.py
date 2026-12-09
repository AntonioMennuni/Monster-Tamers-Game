# Database access for Players: profile and XP data stay in this service's dedicated MySQL instance.
from common import crypto
from common.secrets import read_secret
# Only the Players service connects to this dedicated MySQL database.
import os
import time
from contextlib import contextmanager

import mysql.connector


def connect():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        database=os.environ.get("DB_NAME", "players_db"),
        user=os.environ.get("DB_USER", "players_app"),
        password=read_secret("DB_PASSWORD", "/run/secrets/db-password"),
        connection_timeout=5,
        ssl_ca=os.environ.get("DB_TLS_CA_FILE", "/run/secrets/mysql-ca.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True,
    )


@contextmanager
def transaction():
    # Commit only after the caller finishes; roll back every exception before closing resources.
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


def initialize():
    # Store event results separately so an encounter can be credited only once per player.
    statements = [
        """CREATE TABLE IF NOT EXISTS players (
            player_id VARCHAR(80) PRIMARY KEY, display_name TEXT NOT NULL,
            xp BIGINT UNSIGNED NOT NULL DEFAULT 0
        ) ENGINE=InnoDB""",
        """CREATE TABLE IF NOT EXISTS xp_events (
            player_id VARCHAR(80) NOT NULL, encounter_id VARCHAR(80) NOT NULL,
            outcome VARCHAR(10) NOT NULL, xp_earned INT NOT NULL, xp_after BIGINT NOT NULL,
            PRIMARY KEY (player_id, encounter_id),
            FOREIGN KEY (player_id) REFERENCES players(player_id)
        ) ENGINE=InnoDB""",
    ]
    # Wait for MySQL readiness, then encrypt any legacy display names in place.
    for attempt in range(60):
        try:
            with transaction() as cursor:
                for statement in statements:
                    cursor.execute(statement)
                cursor.execute("ALTER TABLE players MODIFY display_name TEXT NOT NULL")
                cursor.execute("SELECT player_id,display_name FROM players")
                for row in cursor.fetchall():
                    if not row["display_name"].startswith(crypto.PREFIX):
                        cursor.execute("UPDATE players SET display_name=%s WHERE player_id=%s",
                            (crypto.seal(row["display_name"], "display:" + row["player_id"]), row["player_id"]))
            return
        except mysql.connector.Error:
            if attempt == 59:
                raise
            time.sleep(2)
