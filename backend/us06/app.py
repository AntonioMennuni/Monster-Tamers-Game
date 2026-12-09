# Implements the collection API and delegates catalog reads and collection rules to the service modules.
import os
import time

# MySQL connector for persistence and Requests for HTTP calls to US-10.
import mysql.connector
import requests
# Flask builds the HTTP API; jsonify creates JSON responses and request
# provides access to the incoming HTTP request and its JSON body.
from flask import Flask, jsonify, request

# Database connection and schema/bootstrap helpers for this service.
import db
import effects
import rules

# Create the Flask application and register the HTTP routes below on it.
from common import security, crypto

app = Flask(__name__)
security.install(app, "us06")
app.config["MAX_CONTENT_LENGTH"] = 16_384

# URL of the US-10 catalog service. Docker Compose supplies the service DNS
# name and internal port; localhost is only the fallback for local execution.
US10_URL = os.environ.get("US10_URL", "https://localhost:5001").rstrip("/")
TLS_CA_BUNDLE = os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem")
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")

# Maximum wait for the catalog service and the number of starter monsters
# assigned randomly to a newly initialized collection.
REQUEST_TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT_SECONDS", "5"))
INITIAL_COMMON_MONSTERS = int(os.environ.get("INITIAL_COMMON_MONSTERS", "3"))

# Restrict player IDs accepted in URL paths to a safe, simple format.
PLAYER_ID_PATTERN = rules.PLAYER_ID_PATTERN

# Maximum values for monsters characteristics, by rarity. 
# An upgrade adds the same integer amount to every characteristic, 
# while each characteristic is tight to its rarity-specific maximum.
MAX_STATS = rules.CAPS

# Set to True after the database schema is ready.
READY = False


def error(code, message, status=400):
    # Return a consistent JSON error body and the corresponding HTTP status.
    return jsonify(error=code, message=message), status


def valid_player_id(player_id):
    # fullmatch requires the entire ID to follow the allowed character pattern.
    return rules.valid_player_id(player_id)


def catalog_request(path, *, params=None):
    # Request catalog data from US-10 over HTTPS. US-06 never reads US-10's
    # database directly; it uses the catalog API with its service identity.
    try:
        response = requests.get(
            f"{US10_URL}{path}", params=params, timeout=REQUEST_TIMEOUT,
            verify=TLS_CA_BUNDLE, headers=security.service_headers(),
        )
        if response.status_code >= 400:
            # Convert catalog-side HTTP failures to a service error for callers.
            return None, error("catalog_unavailable", "US-10 could not provide catalog data", 502)
        payload = response.json()
        if not isinstance(payload, dict):
            # Callers expect a JSON object with catalog data.
            return None, error("catalog_unavailable", "US-10 returned an invalid response", 502)
        return payload, None
    except (requests.RequestException, ValueError):
        # Handle network/time-out failures and invalid JSON responses.
        app.logger.exception("Cannot contact US-10")
        return None, error("catalog_unavailable", "US-10 is temporarily unavailable", 502)


def get_collection(player_id):
    # Load all monsters owned by this player from US-06's own database.
    connection = db.connect()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """SELECT monster_id AS id, name, rarity, forza, salute, velocita,
                      resistenza, image_url
               FROM player_monsters WHERE player_id=%s ORDER BY acquired_at, name""",
            (player_id,),
        )
        rows = cursor.fetchall()
        cursor.close()
    finally:
        connection.close()
    # Convert database rows into the public response structure, grouping
    # monster characteristics under the "stats" key.
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "rarity": row["rarity"],
            "stats": {
                "forza": row["forza"],
                "salute": row["salute"],
                "velocita": row["velocita"],
                "resistenza": row["resistenza"],
            },
            "image_url": row["image_url"],
        }
        for row in rows
    ]


def player_has_collection(player_id):
    # Check the collection row, which also serves as the one-time initialization
    # marker for the player.
    connection = db.connect()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT 1 FROM player_collections WHERE player_id=%s", (player_id,))
        exists = cursor.fetchone() is not None
        cursor.close()
        return exists
    finally:
        connection.close()


def insert_monster(cursor, player_id, monster):
    # Insert one catalog monster into the player's collection. The caller owns
    # the database transaction and supplies an open cursor.
    stats = monster.get("stats", {})
    cursor.execute(
        """INSERT INTO player_monsters
           (player_id, monster_id, name, rarity, forza, salute, velocita, resistenza, image_url)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            player_id,
            monster["id"],
            monster["name"],
            monster["rarity"],
            stats["forza"],
            stats["salute"],
            stats["velocita"],
            stats["resistenza"],
            monster["image_url"],
        ),
    )


# Health endpoint used by Docker Compose to determine when US-06 can receive
# requests. Return 503 until startup is complete, then return 200.
@app.get("/health")
def health():
    if not READY:
        return jsonify(status="starting"), 503
    return jsonify(status="ok"), 200


# POST creates the initial collection if it does not exist. <player_id> is a
# dynamic Flask path parameter; it is received from the caller.
@app.post("/players/<player_id>/collection/initialize")
def initialize_collection(player_id):
    # Validate the path parameter before using it in database operations.
    if not valid_player_id(player_id):
        return error("invalid_player_id", "Player id contains unsupported characters")

    try:
        # Make initialization idempotent: repeated calls return the existing
        # collection without assigning another set of starter monsters.

        # If the player already has a collection,
        # return it without creating a new one.
        if player_has_collection(player_id):
            return jsonify(
                player_id=player_id,
                initialized=False,
                items=get_collection(player_id),
            ), 200

        # If the player does not have a collection,
        # first fetch the full catalog through US-10's internal REST endpoint.
        catalog, failure = catalog_request("/monsters")
        if failure:
            return failure
        # Selection is separate from persistence, so the common-monster rule
        # and behavior for undersized catalogs can be tested independently.
        try:
            selected = rules.select_starters(catalog.get("items"), INITIAL_COMMON_MONSTERS)
        except ValueError as exc:
            return error("starter_catalog_unavailable", str(exc), 502)
        connection = db.connect()
        created = False
        try:
            cursor = connection.cursor()
            # INSERT IGNORE prevents duplicate collection rows if initialization
            # requests race. Only the request that inserts the row adds starters.
            cursor.execute(
                "INSERT IGNORE INTO player_collections (player_id) VALUES (%s)",
                (player_id,),
            )
            created = cursor.rowcount == 1
            if created:
                for monster in selected:
                    insert_monster(cursor, player_id, monster)
            connection.commit()
            cursor.close()
        except Exception:
            # Roll back both the collection row and monster inserts together.
            connection.rollback()
            raise
        finally:
            connection.close()

        # Return the persisted collection and distinguish first creation (201)
        # from a repeated initialization request (200).
        items = get_collection(player_id)
        return jsonify(player_id=player_id, initialized=created, items=items), 201 if created else 200
    except mysql.connector.Error:
        # Log database details internally and return a generic service error.
        app.logger.exception("Could not initialize player collection")
        return error("collection_unavailable", "Collection is temporarily unavailable", 503)


# GET returns the collection associated with the player ID in the path.
@app.get("/players/<player_id>/collection")
def view_collection(player_id):
    if not valid_player_id(player_id):
        return error("invalid_player_id", "Player id contains unsupported characters")
    try:
        items = get_collection(player_id)
        # Include both the monster list and its count in the JSON response.
        return jsonify(player_id=player_id, items=items, count=len(items)), 200
    except mysql.connector.Error:
        # Log the internal database error and return a service-level response.
        app.logger.exception("Could not read player collection")
        return error("collection_unavailable", "Collection is temporarily unavailable", 503)


# Internal endpoint called by the encounter service after it has decided
# that the player earned a specific monster reward.
@app.post("/internal/players/<player_id>/rewards")
def add_reward_monster(player_id):
    if not valid_player_id(player_id):
        return error("invalid_player_id", "Player id contains unsupported characters")
    return effects.reward(player_id, request.get_json(silent=True), catalog_request, insert_monster)


@app.post("/internal/players/<player_id>/monsters/<monster_id>/upgrade")
def upgrade_monster(player_id, monster_id):
    if not valid_player_id(player_id):
        return error("invalid_player_id", "Player id contains unsupported characters")
    return effects.upgrade(player_id, monster_id, request.get_json(silent=True))


@app.post("/internal/players/<player_id>/upgrades")
def upgrade_batch(player_id):
    """Apply every upgrade for one encounter in a single collection transaction."""
    if not valid_player_id(player_id):
        return error("invalid_player_id", "Player id contains unsupported characters")
    return effects.upgrade_batch(player_id, request.get_json(silent=True))


if __name__ == "__main__":
    # Wait until MySQL accepts connections before initializing the schema.
    db.wait_for_database()

    # Retry schema creation while MySQL starts. The health endpoint continues
    # returning 503 until READY is set to True.
    while True:
        try:
            db.initialize_schema()
            READY = True
            print("US-06 collection database is ready", flush=True)
            break
        except mysql.connector.Error as exc:
            app.logger.warning("Waiting to initialize collection schema: %s", exc)
            time.sleep(2)

    # Listen on the container's internal interfaces; only the Gateway publishes a port.
    app.run(host="0.0.0.0", port=5000, ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))  # nosec B104
