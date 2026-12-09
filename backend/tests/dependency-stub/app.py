# Controllable HTTP substitute for dependencies in component tests.
# This is not a game microservice and does not appear in the application Compose setup.
# It records incoming requests and can respond with errors or delays selected by the test.
# The service under test remains real: its rules and database are not replaced.
import copy
import os
import threading
import time

from flask import Flask, Response, jsonify, request

app = Flask(__name__)
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")
# Flask can handle concurrent requests, especially during timeouts.
# The lock protects shared structures; RLock allows re-entry by the same thread.
lock = threading.RLock()
calls = []  # Log of HTTP calls received from the service under test.
state = {}  # Simulated data: monsters, XP, applied operations, and failure configuration.


def monster(identifier, rarity="comune", value=100):
    # Create a complete mock monster record in the JSON format expected by services.
    return {"id": identifier, "name": identifier.title(), "rarity": rarity,
            "stats": {key: value for key in ("forza", "salute", "velocita", "resistenza")},
            "image_url": "http://example.invalid/" + identifier + ".svg"}


def reset():
    # Reset fixtures, XP, receipts, and calls so each scenario starts from known data.
    with lock:
        calls.clear()
        state.clear()
        state.update(outcome="win", initial_xp=0, fault=None,
                     catalog_owned=False, xp=0, xp_events={}, effects={}, owned={
                         m["id"]: m for m in [monster("common-a"), monster("common-b"), monster("common-c")]
                     })


def collection_catalog():
    # Three common monsters at 100 plus two rewards: selecting three from three candidates gives a known set.
    return [monster("common-a"), monster("common-b"), monster("common-c"),
            monster("rare-prize", "raro", 120), monster("epic-prize", "epico", 150)]


def encounter_catalog():
    # Return controlled opponents to make wins, draws, and losses repeatable.
    # Catalog matches the collection to test the case where no rewards are available.
    if state["catalog_owned"]:
        return copy.deepcopy(list(state["owned"].values()))
    # Player monsters start at 100. Opponents at 50/100/150 produce the desired
    # outcome through the REAL Encounters rules.
    value = {"win": 50, "draw": 100, "loss": 150, "reward": 50}[state["outcome"]]
    # A single available epic makes reward selection deterministic in the reward scenario.
    rarity = "epico" if state["outcome"] == "reward" else "comune"
    count = 1 if state["outcome"] == "reward" else 3
    return [monster("enemy-" + letter, rarity, value) for letter in "abc"[:count]]


reset()


@app.get("/health")
def health():
    # Report that the stub is ready without adding a call to the test log.
    return jsonify(status="ok")


@app.post("/__reset")
def reset_endpoint():
    # Test command that resets only the stub; it does not modify the tested service's database.
    reset()
    return jsonify(calls=0)


@app.post("/__configure")
def configure():
    # Set the scenario and failure requested by the test using controlled suite fixtures.
    body = request.get_json()
    with lock:
        for key in ("outcome", "catalog_owned", "fault"):
            if key in body:
                state[key] = body[key]
        if "initial_xp" in body:
            state["initial_xp"] = state["xp"] = body["initial_xp"]
    return jsonify(configured=True)


@app.get("/__calls")
def recorded_calls():
    # Allow Bruno to check which requests the service sent to its dependencies.
    with lock:
        # Copy data while protected so other requests cannot change the response being built.
        return jsonify(copy.deepcopy(calls))


@app.get("/__state")
def inspect_state():
    # Expose simulated effects so tests can check that retries do not duplicate them.
    with lock:
        return jsonify(xp=state["xp"], xp_event_count=len(state["xp_events"]),
                       effect_count=len(state["effects"]), owned=list(state["owned"].values()))


@app.before_request
def record_and_fault():
    # Before responding, record the call and apply the selected failure, if any.
    # Control and health commands are not application calls and should not be counted.
    if request.path.startswith("/__") or request.path == "/health":
        return
    with lock:
        calls.append({"method": request.method, "path": request.path,
                      "body": request.get_json(silent=True), "query": request.args.to_dict()})
        # Identify which simulated dependency should fail.
        target = ("catalog" if request.path.startswith("/monsters") else
                  "xp" if request.path.endswith("/xp") else
                  "upgrade" if request.path.endswith("/upgrade") else
                  "reward" if request.path.endswith("/rewards") else "profile")
        fault = copy.deepcopy(state["fault"])
        if not fault or fault["target"] != target:
            return
        if fault["mode"] == "lost_reply":
            # Let delivery complete and delay ONLY the final response.
            # The failure is consumed immediately, so the next attempt can be confirmed.
            request.environ["stub.lost_reply"] = True
            state["fault"] = None
            return
    # Wait outside the lock so the stub can still answer other requests.
    # The 2-second delay exceeds the 0.4-second timeout in the test Compose files.
    if fault["mode"] == "timeout":
        time.sleep(2)
        return jsonify(error="stub_timeout", message="Deliberately slow dependency"), 503
    # HTTP 200 is not enough: the service must detect that the content is not valid JSON.
    if fault["mode"] == "invalid_json":
        return Response("not-json", content_type="text/plain")
    return jsonify(error="stub_failure", message="Deliberate dependency failure"), 503


@app.after_request
def lose_reply(response):
    # Delay a response after applying the effect to simulate a lost confirmation.
    if request.environ.get("stub.lost_reply"):
        time.sleep(2)
    return response


@app.get("/monsters")
def catalog():
    # Collection uses a fixed catalog to assign the three initial common monsters.
    # Encounters instead uses the opponents defined by the configured scenario.
    # Expose the mock catalog for the service under test.
    import os
    with lock:
        items = collection_catalog() if os.environ.get("STUB_ROLE") == "catalog" else encounter_catalog()
    return jsonify(items=items, count=len(items))


@app.get("/monsters/<monster_id>")
def catalog_details(monster_id):
    # Return a known record or 404 without querying the real Catalog service.
    item = next((m for m in collection_catalog() if m["id"] == monster_id), None)
    return (jsonify(item), 200) if item else (jsonify(error="monster_not_found", message="Unknown fixture monster"), 404)


@app.get("/players/<player_id>")
def profile(player_id):
    # Replace profile reads by returning the player and scenario XP.
    return jsonify(player_id=player_id, display_name="Component Player", xp=state["xp"],
                   next_reward_at=(state["xp"] // 150 + 1) * 150)


@app.get("/players/<player_id>/collection")
def collection(player_id):
    # Replace owned-monster reads, including any simulated changes.
    with lock:
        items = copy.deepcopy(list(state["owned"].values()))
    return jsonify(player_id=player_id, items=items, count=len(items))


@app.post("/internal/players/<player_id>/monsters/<monster_id>/upgrade")
def upgrade(player_id, monster_id):
    # Simulate applying an upgrade only once per operation_id.
    body = request.get_json()
    key = body["operation_id"]
    with lock:
        # The receipt makes retries harmless: return the previous result.
        if key not in state["effects"]:
            item = state["owned"][monster_id]
            item["stats"] = {k: v + body["amount"] for k, v in item["stats"].items()}
            state["effects"][key] = {"player_id": player_id, "monster_id": monster_id,
                                     "amount": body["amount"], "stats": copy.deepcopy(item["stats"]), "maxed": False}
        return jsonify(state["effects"][key])


@app.post("/internal/players/<player_id>/upgrades")
def upgrade_batch(player_id):
    # Simulate a Collection batch while keeping a receipt for each monster.
    body = request.get_json()
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= 3:
        return jsonify(error="invalid_request"), 400
    if any(not isinstance(item, dict) or set(item) != {"operation_id", "monster_id", "amount"}
           for item in items):
        return jsonify(error="invalid_request"), 400
    if (len({item["operation_id"] for item in items}) != len(items)
            or len({item["monster_id"] for item in items}) != len(items)):
        return jsonify(error="invalid_request"), 400
    with lock:
        results, pending = [], []
        for item in items:
            key = item["operation_id"]
            previous = state["effects"].get(key)
            if previous:
                if previous["monster_id"] != item["monster_id"] or previous["amount"] != item["amount"]:
                    return jsonify(error="operation_conflict"), 409
                results.append(copy.deepcopy(previous))
                continue
            monster = state["owned"].get(item["monster_id"])
            if monster is None:
                return jsonify(error="owned_monster_not_found"), 404
            if type(item["amount"]) is not int or item["amount"] < 0:
                return jsonify(error="invalid_amount"), 400
            updated = {key: value + item["amount"] for key, value in monster["stats"].items()}
            result = {"player_id": player_id, "monster_id": item["monster_id"], "amount": item["amount"],
                      "stats": updated, "maxed": False}
            pending.append((key, monster, result))
            results.append(copy.deepcopy(result))
        # Update state only after validating the entire batch.
        for key, monster, result in pending:
            monster["stats"] = copy.deepcopy(result["stats"])
            state["effects"][key] = copy.deepcopy(result)
        return jsonify(player_id=player_id, items=results), 200


@app.post("/internal/players/<player_id>/xp")
def xp(player_id):
    # Simulate cumulative XP, crossed thresholds, and retries without duplicate credits.
    body = request.get_json()
    key = body["encounter_id"]
    # The stub follows the Players contract: it receives the outcome and calculates points.
    earned = {"win": 50, "draw": 25, "loss": 0}[body["outcome"]]
    with lock:
        if key not in state["xp_events"]:
            before = state["xp"]
            state["xp"] += earned
            thresholds = [step * 150 for step in range(before // 150 + 1, state["xp"] // 150 + 1)]
            state["xp_events"][key] = {"xp_earned": earned, "xp_after": state["xp"], "reward_thresholds": thresholds}
        return jsonify(player_id=player_id, encounter_id=key, **state["xp_events"][key])


@app.post("/internal/players/<player_id>/rewards")
def reward(player_id):
    # Simulate monster delivery; the same operation_id returns the previous receipt.
    body = request.get_json()
    key = body["operation_id"]
    with lock:
        # The receipt makes retries harmless: return the previous result.
        if key not in state["effects"]:
            item = next(m for m in encounter_catalog() if m["id"] == body["monster_id"])
            state["owned"][item["id"]] = item
            state["effects"][key] = {"player_id": player_id, "monster": item}
        return jsonify(state["effects"][key]), 201


# The stub must handle concurrent requests even while a response is delayed.
if __name__ == "__main__":
    # Listen in the isolated test container; the host port is restricted to localhost.
    app.run(host="0.0.0.0", port=5000, threaded=True,  # nosec B104
            ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))
