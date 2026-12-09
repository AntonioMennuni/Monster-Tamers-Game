# Player profiles, cumulative XP, and reward thresholds protected by JWT.
import os

import mysql.connector
from flask import Flask, jsonify, request

import db
import rules
from rules import Problem

from common import security, crypto
from common.audit import audit

app = Flask(__name__)
security.install(app, "players")
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")
app.config["MAX_CONTENT_LENGTH"] = 16_384
READY = False


@app.errorhandler(Problem)
def problem(exc):
    return jsonify(error=exc.code, message=exc.message), exc.status


@app.errorhandler(mysql.connector.Error)
def database_error(exc):
    app.logger.exception("Players database operation failed")
    return jsonify(error="players_unavailable", message="Players database is temporarily unavailable"), 503


@app.before_request
def validate_player():
    player_id = (request.view_args or {}).get("player_id")
    if player_id is not None and not rules.ID.fullmatch(player_id):
        raise Problem("invalid_player_id", "Invalid player ID")


def json_body(fields):
    # Require the exact field set so clients cannot smuggle unsupported data.
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != set(fields):
        raise Problem("invalid_request", "Expected exactly: " + ", ".join(fields))
    return body


@app.get("/health")
def health():
    # Readiness stays false until database initialization has completed.
    return jsonify(status="ok" if READY else "starting"), 200 if READY else 503


@app.post("/internal/players")
def create_profile():
    # Internal fixture/provisioning API. This does not register an authenticated account.
    body = json_body(["player_id", "display_name"])
    name = body["display_name"]
    rules.validate_profile(body["player_id"], name)
    with db.transaction() as cursor:
        # INSERT IGNORE makes provisioning safe to retry without resetting existing XP.
        cursor.execute("INSERT IGNORE INTO players (player_id, display_name) VALUES (%s, %s)",
                       (body["player_id"], crypto.seal(name, "display:" + body["player_id"])))
    return jsonify(player_id=body["player_id"]), 200


@app.get("/players/<player_id>")
def profile(player_id):
    with db.transaction() as cursor:
        cursor.execute("SELECT player_id, display_name, xp FROM players WHERE player_id=%s", (player_id,))
        player = cursor.fetchone()
        if player is None:
            raise Problem("player_not_found", "Player does not exist", 404)
        # Decrypt the display name only for the response; the stored value remains encrypted.
        player["display_name"] = crypto.unseal(player["display_name"], "display:" + player_id)
        player["next_reward_at"] = rules.next_reward_at(player["xp"])
    audit("profile_read", "success", user=player_id)
    return jsonify(player), 200


@app.post("/internal/players/<player_id>/xp")
def award_xp(player_id):
    # Encounters reports only the outcome; the Players service calculates XP.
    body = json_body(["encounter_id", "outcome"])
    encounter_id, outcome = body["encounter_id"], body["outcome"]
    rules.validate_event(encounter_id, outcome)
    earned = rules.xp_for_outcome(outcome)
    with db.transaction() as cursor:
        # Serialize XP updates for this player, including retries and concurrent encounters.
        cursor.execute("SELECT xp FROM players WHERE player_id=%s FOR UPDATE", (player_id,))
        player = cursor.fetchone()
        if player is None:
            raise Problem("player_not_found", "Player does not exist", 404)
        cursor.execute("SELECT * FROM xp_events WHERE player_id=%s AND encounter_id=%s", (player_id, encounter_id))
        previous = cursor.fetchone()
        total, thresholds, repeated = rules.credit_result(player["xp"], previous, outcome)
        if not repeated:
            # Store the updated balance and its receipt together to make retries idempotent.
            cursor.execute("UPDATE players SET xp=%s WHERE player_id=%s", (total, player_id))
            cursor.execute("INSERT INTO xp_events VALUES (%s,%s,%s,%s,%s)",
                           (player_id, encounter_id, outcome, earned, total))
        # The rules rebuild thresholds even for an event that has already been recorded.
        # Reading the event and applying updates remain in the same transaction.
    return jsonify(player_id=player_id, encounter_id=encounter_id, xp_earned=earned,
                   xp_after=total, reward_thresholds=thresholds), 200


if __name__ == "__main__":
    db.initialize()
    READY = True
    # Listen on the container's internal interfaces; only the Gateway publishes a port.
    app.run(host="0.0.0.0", port=5000, ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))  # nosec B104
