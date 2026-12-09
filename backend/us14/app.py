# Teams, simulated encounters, history and recoverable server-side progression.
import json
import os
import random
import re
import time
import uuid
from datetime import datetime, timezone

import mysql.connector
import requests
from flask import Flask, jsonify, request

import db
import rules

from common import security, crypto

app = Flask(__name__)
security.install(app, "us14")
app.config["MAX_CONTENT_LENGTH"] = 16_384
READY = False
ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
URLS = {name: os.environ.get(key, default).rstrip("/") for name, key, default in [
    ("collection", "US06_URL", "https://us06-collection:5000"),
    ("catalog", "US10_URL", "https://us10-catalog:5000"),
    ("players", "PLAYERS_URL", "https://players:5000"),
]}
TLS_CA_BUNDLE = os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem")
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")
TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT_SECONDS", "5"))
ENCOUNTER_DELAY_MIN_SECONDS = int(os.environ.get("ENCOUNTER_DELAY_MIN_SECONDS", "0"))
ENCOUNTER_DELAY_MAX_SECONDS = int(os.environ.get("ENCOUNTER_DELAY_MAX_SECONDS", "1"))
if ENCOUNTER_DELAY_MIN_SECONDS < 0 or ENCOUNTER_DELAY_MAX_SECONDS < ENCOUNTER_DELAY_MIN_SECONDS:
    raise RuntimeError("Encounter delay must have non-negative ordered bounds")


class Problem(Exception):
    def __init__(self, code, message, status=400):
        self.code, self.message, self.status = code, message, status


@app.errorhandler(Problem)
def problem(exc):
    return jsonify(error=exc.code, message=exc.message), exc.status


@app.errorhandler(db.Busy)
def busy(exc):
    return jsonify(error="player_busy", message="An operation is already running for this player; retry shortly"), 409


@app.errorhandler(mysql.connector.Error)
def database_error(exc):
    app.logger.exception("Encounter database operation failed")
    return jsonify(error="encounters_unavailable", message="Encounter database is temporarily unavailable"), 503


@app.before_request
def validate_player():
    for key in ("player_id", "encounter_id"):
        value = (request.view_args or {}).get(key)
        if value is not None and not ID.fullmatch(value):
            raise Problem("invalid_id", "Invalid " + key)


def remote(service, method, path, body=None):
    # Internal calls use service credentials and the shared CA bundle; normalize upstream failures.
    try:
        response = requests.request(method, URLS[service] + path, json=body, headers=security.service_headers(),
                                    timeout=TIMEOUT, verify=TLS_CA_BUNDLE)
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Expected object JSON")
    except requests.Timeout as exc:
        raise Problem("upstream_timeout", service + " did not respond in time", 504) from exc
    except (requests.RequestException, ValueError) as exc:
        raise Problem("upstream_unavailable", service + " is temporarily unavailable", 502) from exc
    if not response.ok:
        raise Problem(payload.get("error", "upstream_error"), payload.get("message", service + " rejected the operation"),
                      response.status_code if response.status_code in (400, 404, 409) else 502)
    return payload


def collection(player_id):
    return remote("collection", "GET", f"/players/{player_id}/collection")["items"]


def body_with(fields):
    # Reject both missing and unexpected fields so each endpoint has a strict request shape.
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != set(fields):
        raise Problem("invalid_request", "Expected exactly: " + ", ".join(fields))
    return body


def team_ids(cursor, player_id):
    cursor.execute("SELECT monster_ids FROM teams WHERE player_id=%s", (player_id,))
    row = cursor.fetchone()
    # An absent row means the player has not saved a team yet.
    return crypto.unseal_json(row["monster_ids"], "team:" + player_id) if row else []


def validated_team(ids, owned, allow_empty=False):
    try:
        return rules.validate_team(ids, owned, allow_empty)
    except ValueError as exc:
        raise Problem("invalid_team", str(exc)) from exc


@app.get("/health")
def health():
    return jsonify(status="ok" if READY else "starting"), 200 if READY else 503


@app.get("/encounter-options")
def encounter_options():
    return jsonify(items=[{"team_size": n, "label": f"{n}v{n}"} for n in (1, 2, 3)],
                   scoring="sum_of_rounded_weighted_monster_scores", xp={"win": 50, "draw": 25, "loss": 0}), 200


@app.route("/players/<player_id>/team", methods=["GET", "PUT"])
def team(player_id):
    # Verify the player with the owning service before exposing or changing their team.
    remote("players", "GET", f"/players/{player_id}")
    if request.method == "GET":
        with db.session() as cursor:
            ids = team_ids(cursor, player_id)
        members = validated_team(ids, collection(player_id), allow_empty=True)
        return jsonify(monster_ids=ids, items=members, valid=bool(members)), 200
    body = body_with(["monster_ids"])
    with db.session(player_id) as cursor:
        # Do not let a team change alter the participants of an in-progress encounter.
        if db.pending(cursor, player_id):
            raise Problem("encounter_pending", "Complete the pending encounter before changing the team", 409)
        members = validated_team(body["monster_ids"], collection(player_id), allow_empty=True)
        cursor.execute("INSERT INTO teams (player_id,monster_ids) VALUES (%s,%s) ON DUPLICATE KEY UPDATE monster_ids=VALUES(monster_ids)",
                       (player_id, crypto.seal_json(body["monster_ids"], "team:" + player_id)))
    return jsonify(monster_ids=body["monster_ids"], items=members, valid=bool(members)), 200


def finish(cursor, encounter):
    # Completed encounters are immutable; pending ones can safely resume after a failure.
    if encounter["status"] == "completed":
        return encounter
    player_id, encounter_id = encounter["player_id"], encounter["encounter_id"]
    try:
        # Each downstream operation has a stable ID. Checkpoints are committed in
        # US-14 before selecting rewards or contacting another service.
        if encounter["upgrades"]:
            batch = {
                "items": [
                    {"operation_id": f"{encounter_id}:{item['monster_id']}",
                     "monster_id": item["monster_id"], "amount": item["amount"]}
                    for item in encounter["upgrades"]
                ]
            }
            result = remote("collection", "POST", f"/internal/players/{player_id}/upgrades", batch)
            encounter["upgrade_results"] = result["items"]
        else:
            encounter["upgrade_results"] = []
        # Players is the only service that decides how much XP an outcome is worth.
        xp = remote("players", "POST", f"/internal/players/{player_id}/xp", {
            "encounter_id": encounter_id, "outcome": encounter["outcome"],
        })
        encounter["xp_earned"] = xp["xp_earned"]
        encounter["xp_after"] = xp["xp_after"]
        db.save(cursor, encounter)
        for threshold_xp in xp["reward_thresholds"]:
            choice = next((r for r in encounter["rewards"] if r["threshold_xp"] == threshold_xp), None)
            if choice is None:
                catalog = remote("catalog", "GET", "/monsters")["items"]
                monster = rules.choose_reward(catalog, {m["id"] for m in collection(player_id)})
                choice = {"reward_id": f"{encounter_id}:threshold:{threshold_xp}",
                          "threshold_xp": threshold_xp, "monster": monster,
                          "status": "assigned" if monster else "exhausted"}
                encounter["rewards"].append(choice)
                # Persist the random selection BEFORE delivery, so retries cannot re-roll.
                db.save(cursor, encounter)
            if choice["monster"]:
                remote("collection", "POST", f"/internal/players/{player_id}/rewards", {
                    "monster_id": choice["monster"]["id"], "operation_id": choice["reward_id"],
                })
        encounter["status"] = "completed"
        encounter.pop("last_error", None)
        db.save(cursor, encounter)
        return encounter
    except Problem as exc:
        # Save the partial result so the resolve endpoint can retry outstanding side effects.
        encounter["last_error"] = {"error": exc.code, "message": exc.message}
        db.save(cursor, encounter)
        return encounter


def finished_response(cursor, encounter, created=False):
    result = finish(cursor, encounter)
    # 202 explicitly means side effects are incomplete. GET is read-only;
    # POST to the encounter's /resolve resource resumes the same result.
    return jsonify(result), (201 if created else 200) if result["status"] == "completed" else 202


@app.post("/players/<player_id>/encounters")
def start_encounter(player_id):
    body = body_with(["request_id"])
    key = body["request_id"]
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise Problem("invalid_request_id", "request_id must contain 1-80 letters, digits, hyphens or underscores")
    with db.session(player_id) as cursor:
        # request_id makes client retries idempotent and returns the original encounter.
        cursor.execute("SELECT encounter_id,player_id,payload FROM encounters WHERE player_id=%s AND request_id=%s", (player_id, key))
        existing = db.decode(cursor.fetchone())
        if existing:
            return finished_response(cursor, existing)
        active = db.pending(cursor, player_id)
        if active:
            raise Problem("encounter_pending", "Resume encounter " + active["encounter_id"] + " before starting another", 409)
        remote("players", "GET", f"/players/{player_id}")
        members = validated_team(team_ids(cursor, player_id), collection(player_id))
        catalog = remote("catalog", "GET", "/monsters")["items"]
        # Add a short, random battle interval before calculating a new outcome.
        # Repeated requests find the saved encounter above and do not wait again.
        time.sleep(random.randint(ENCOUNTER_DELAY_MIN_SECONDS, ENCOUNTER_DELAY_MAX_SECONDS))
        try:
            result = rules.resolve(members, catalog)
        except ValueError as exc:
            raise Problem("matchmaking_unavailable", str(exc), 503) from exc
        result.update(encounter_id=str(uuid.uuid4()), player_id=player_id, request_id=key,
                      created_at=datetime.now(timezone.utc).isoformat(), status="pending", rewards=[])
        cursor.execute("INSERT INTO encounters (encounter_id,player_id,request_id,status,payload) VALUES (%s,%s,%s,%s,%s)",
                       (result["encounter_id"], player_id, key, "pending", crypto.seal_json(result, "encounter:" + result["encounter_id"])))
        return finished_response(cursor, result, created=True)


@app.get("/players/<player_id>/encounters")
def history(player_id):
    remote("players", "GET", f"/players/{player_id}")
    try:
        limit = int(request.args.get("limit", "20"))
        offset = int(request.args.get("offset", "0"))
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError()
    except ValueError:
        raise Problem("invalid_pagination", "limit must be 1-100 and offset non-negative")
    with db.session() as cursor:
        cursor.execute("SELECT COUNT(*) AS count FROM encounters WHERE player_id=%s", (player_id,))
        count = cursor.fetchone()["count"]
        # Use a stable tie-breaker so pagination does not reshuffle equal timestamps.
        cursor.execute("SELECT encounter_id,player_id,payload FROM encounters WHERE player_id=%s ORDER BY created_at DESC,encounter_id DESC LIMIT %s OFFSET %s", (player_id, limit, offset))
        items = [db.decode(row) for row in cursor.fetchall()]
    return jsonify(items=items, count=count, limit=limit, offset=offset), 200


@app.get("/players/<player_id>/encounters/current")
def current_encounter(player_id):
    with db.session() as cursor:
        cursor.execute("SELECT encounter_id,player_id,payload FROM encounters WHERE player_id=%s ORDER BY created_at DESC,encounter_id DESC LIMIT 1", (player_id,))
        encounter = db.decode(cursor.fetchone())
    if encounter is None:
        raise Problem("encounter_not_found", "No encounter has been started", 404)
    return jsonify(encounter), 200


@app.route("/players/<player_id>/encounters/<encounter_id>", methods=["GET"])
@app.post("/players/<player_id>/encounters/<encounter_id>/resolve")
def encounter_details(player_id, encounter_id):
    if request.method == "POST":
        body_with([])
    # Resolution mutates state and needs a player lock; fetching details remains read-only.
    with db.session(player_id if request.method == "POST" else None) as cursor:
        cursor.execute("SELECT encounter_id,player_id,payload FROM encounters WHERE player_id=%s AND encounter_id=%s", (player_id, encounter_id))
        encounter = db.decode(cursor.fetchone())
        if encounter is None:
            raise Problem("encounter_not_found", "Encounter does not exist for this player", 404)
        return finished_response(cursor, encounter) if request.method == "POST" else (jsonify(encounter), 200)


if __name__ == "__main__":
    db.initialize()
    READY = True
    # Listen on the container's internal interfaces; only the Gateway publishes a port.
    app.run(host="0.0.0.0", port=5000, ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))  # nosec B104
