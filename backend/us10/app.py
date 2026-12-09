# Implements the catalog API, loads monster data, and serves the catalog's public image resources.
import os
import time

from flask import Flask, jsonify, make_response, request, send_file
import mysql.connector

import db
from catalog import parse_catalog
from football_art import CLUB_IDENTITIES, portrait_file

from common import security, crypto

app = Flask(__name__)
security.install(app, "us10")
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")
CATALOG_FILE = os.environ.get("CATALOG_FILE", "/app/monsters.txt")
PUBLIC_GATEWAY_URL = os.environ.get("PUBLIC_GATEWAY_URL", "https://localhost:8000").rstrip("/")
READY = False

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS monster_catalog (
    id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    rarity ENUM('comune', 'raro', 'epico') NOT NULL,
    forza INT NOT NULL,
    salute INT NOT NULL,
    velocita INT NOT NULL,
    resistenza INT NOT NULL,
    image_svg MEDIUMTEXT NOT NULL,
    UNIQUE KEY uq_monster_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""


def seed_catalog():
    # Upsert makes startup safe to repeat and refreshes records when the source file changes.
    monsters = parse_catalog(CATALOG_FILE)
    connection = db.connect()
    try:
        cursor = connection.cursor()
        cursor.execute(CREATE_TABLE)
        cursor.executemany(
            """INSERT INTO monster_catalog
               (id, name, rarity, forza, salute, velocita, resistenza, image_svg)
               VALUES (%(id)s, %(name)s, %(rarity)s, %(forza)s, %(salute)s,
                       %(velocita)s, %(resistenza)s, %(image_svg)s)
               ON DUPLICATE KEY UPDATE name=VALUES(name), rarity=VALUES(rarity),
                 forza=VALUES(forza), salute=VALUES(salute), velocita=VALUES(velocita),
                 resistenza=VALUES(resistenza), image_svg=VALUES(image_svg)""",
            monsters,
        )
        connection.commit()
        cursor.close()
        return len(monsters)
    finally:
        connection.close()


def public_record(row):
    # Keep stored artwork out of JSON responses; clients receive it through the image route.
    record = {
        "id": row["id"],
        "name": row["name"],
        "rarity": row["rarity"],
        "stats": {
            "forza": row["forza"],
            "salute": row["salute"],
            "velocita": row["velocita"],
            "resistenza": row["resistenza"],
        },
        "image_url": f"{PUBLIC_GATEWAY_URL}/api/v1/catalog/monsters/{row['id']}/image",
    }
    # Presentation metadata: no additional database columns or game characteristics.
    identity = CLUB_IDENTITIES.get(row["id"])
    if identity:
        record.update(club=identity["club"], club_rank=identity["rank"],
                      club_country=identity["country"], club_monogram=identity["monogram"])
    return record


def get_monsters(rarity=None):
    connection = db.connect()
    try:
        cursor = connection.cursor(dictionary=True)
        if rarity:
            # Bind the filter as a SQL parameter instead of interpolating request input.
            cursor.execute(
                "SELECT id, name, rarity, forza, salute, velocita, resistenza "
                "FROM monster_catalog WHERE rarity=%s ORDER BY name",
                (rarity,),
            )
        else:
            cursor.execute(
                "SELECT id, name, rarity, forza, salute, velocita, resistenza "
                "FROM monster_catalog ORDER BY name"
            )
        rows = cursor.fetchall()
        cursor.close()
        return [public_record(row) for row in rows]
    finally:
        connection.close()


@app.get("/health")
def health():
    if not READY:
        return jsonify(status="starting"), 503
    return jsonify(status="ok"), 200


@app.get("/monsters")
def list_monsters():
    rarity = request.args.get("rarity")
    # Validate against the supported enum before querying the database.
    if rarity and rarity not in {"comune", "raro", "epico"}:
        return jsonify(error="invalid_rarity", message="rarity must be comune, raro or epico"), 400
    try:
        items = get_monsters(rarity)
        return jsonify(items=items, count=len(items)), 200
    except mysql.connector.Error:
        app.logger.exception("Could not read monster catalog")
        return jsonify(error="catalog_unavailable", message="Catalog is temporarily unavailable"), 503


@app.get("/monsters/<monster_id>")
def get_monster(monster_id):
    connection = db.connect()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, name, rarity, forza, salute, velocita, resistenza "
            "FROM monster_catalog WHERE id=%s",
            (monster_id,),
        )
        row = cursor.fetchone()
        cursor.close()
        if row is None:
            return jsonify(error="monster_not_found", message="Monster does not exist"), 404
        return jsonify(public_record(row)), 200
    except mysql.connector.Error:
        app.logger.exception("Could not read monster details")
        return jsonify(error="catalog_unavailable", message="Catalog is temporarily unavailable"), 503
    finally:
        connection.close()


@app.get("/monsters/<monster_id>/image")
def get_monster_image(monster_id):
    connection = db.connect()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT image_svg FROM monster_catalog WHERE id=%s", (monster_id,))
        row = cursor.fetchone()
        cursor.close()
        if row is None:
            return jsonify(error="monster_not_found", message="Monster image does not exist"), 404
        # The same protected endpoint serves the optimized portrait, when available.
        # The SVG drawing remains a fallback for catalogs without raster artwork.
        portrait = portrait_file(monster_id)
        if portrait:
            return send_file(portrait, mimetype="image/jpeg", conditional=True, max_age=3600)
        # Older or incomplete catalogs can still serve their stored vector illustration.
        response = make_response(row[0], 200)
        response.headers["Content-Type"] = "image/svg+xml; charset=utf-8"
        response.headers["Cache-Control"] = "public, max-age=3600"
        return response
    except mysql.connector.Error:
        app.logger.exception("Could not read monster image")
        return jsonify(error="catalog_unavailable", message="Catalog is temporarily unavailable"), 503
    finally:
        connection.close()


if __name__ == "__main__":
    db.wait_for_database()
    # Do not report healthy until the catalog has been loaded successfully.
    while True:
        try:
            seeded = seed_catalog()
            print(f"US-10 loaded {seeded} monsters from {CATALOG_FILE}", flush=True)
            READY = True
            break
        except mysql.connector.Error as exc:
            app.logger.warning("Waiting to seed catalog: %s", exc)
            time.sleep(2)
    # Listen on the container's internal interfaces; only the Gateway publishes a port.
    app.run(host="0.0.0.0", port=5000, ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))  # nosec B104
