# Create repeatable initial data by calling the real microservice APIs.
# This prepares the test environment; the assertions then go through the Gateway.
# Application rules are not imported, stubs are not used, and SQL is not written.
# Databases must be fresh so previous progress cannot be confused with test data.
import json
import os
import ssl
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen


URLS = {"players": "https://players:5000", "collection": "https://us06-collection:5000",
        "catalog": "https://us10-catalog:5000", "encounters": "https://us14-encounters:5000"}
TLS_CA_BUNDLE = os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem")
TLS_CONTEXT = ssl.create_default_context(cafile=TLS_CA_BUNDLE)
def fixture_token():
    # Authenticate the fixture preparer; game operations still use real service APIs.
    password = Path("/run/secrets/test-admin-password").read_text(encoding="utf-8").strip()
    data = urlencode({"grant_type":"password", "username":"security-admin", "password":password}).encode()
    login = Request("https://auth:5000/token", data=data, headers={"Content-Type":"application/x-www-form-urlencoded"})
    # Use the fixed HTTPS Auth origin; callers cannot select a URL scheme.
    with urlopen(login, timeout=30, context=TLS_CONTEXT) as response:  # nosec B310
        return json.load(response)["access_token"]

TOKEN = None
EPIC_CAPS = {"forza": 600, "salute": 750, "velocita": 500, "resistenza": 1000}


def call(service, method, path, body=None):
    # Send a real request and stop preparation immediately on an unexpected status.
    global TOKEN
    if TOKEN is None: TOKEN = fixture_token()
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(URLS[service] + path, data=data, method=method,
                      headers={"Content-Type": "application/json", "Authorization":"Bearer " + TOKEN})
    try:
        # The HTTPS service prefix comes from the fixed URLS map; the path is a local fixture value.
        with urlopen(request, timeout=15, context=TLS_CONTEXT) as response:  # nosec B310
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Preparazione fallita: {service} {method} {path}: "
                           f"HTTP {exc.code} {exc.read().decode('utf-8')}") from exc


def score(stats):
    # Independently calculate the weighted score, rounding half values upward.
    total = sum(stats[key] * weight for key, weight in
                (("forza", 7), ("salute", 6), ("velocita", 3), ("resistenza", 5)))
    return (2 * total + 21) // 42


def prepare_player(player_id, catalog, epic_count, initial_xp, complete_catalog=False):
    # Prepare a strong player to guarantee wins without fixing the random opponents.
    call("players", "POST", "/internal/players", {"player_id": player_id, "display_name": "Integration Tamer"})
    profile = call("players", "GET", f"/players/{player_id}")
    history = call("encounters", "GET", f"/players/{player_id}/encounters")
    if profile["xp"] or history["count"]:
        raise RuntimeError("Ambiente gia usato: eseguire down e ricrearlo prima della suite.")
    owned = call("collection", "POST", f"/players/{player_id}/collection/initialize")["items"]
    owned_ids = {monster["id"] for monster in owned}
    epics = sorted((monster for monster in catalog if monster["rarity"] == "epico"), key=lambda m: m["id"])[:epic_count]
    if len(epics) != epic_count:
        raise RuntimeError("Il catalogo non contiene abbastanza epici per la preparazione.")
    prizes = catalog if complete_catalog else epics
    for monster in prizes:
        if monster["id"] not in owned_ids:
            call("collection", "POST", f"/internal/players/{player_id}/rewards",
                 {"operation_id": "fixture-reward-" + monster["id"], "monster_id": monster["id"]})

    # Opponents remain random and come from the real catalog. Raise each selected
    # epic above the maximum initial catalog score so its team wins any same-size draw.
    maximum = max(score(monster["stats"]) for monster in catalog)
    for monster in epics:
        for amount in range(0, 1001, 10):
            stats = {key: min(cap, monster["stats"][key] + amount) for key, cap in EPIC_CAPS.items()}
            if score(stats) > maximum:
                break
        else:
            raise RuntimeError("Non si puo preparare una squadra certamente vincente.")
        call("collection", "POST", f"/internal/players/{player_id}/monsters/{monster['id']}/upgrade",
             {"operation_id": "fixture-upgrade-" + monster["id"], "amount": amount})

    # These are setup credits, not encounters under test. They prepare players at
    # 125 XP (to cross 150) or 100 XP (for the recovery scenario).
    events = ["win", "win"] + (["draw"] if initial_xp == 125 else [])
    for index, outcome in enumerate(events):
        result = call("players", "POST", f"/internal/players/{player_id}/xp",
                      {"encounter_id": f"fixture-{index}", "outcome": outcome})
    if result["xp_after"] != initial_xp or result["reward_thresholds"]:
        raise RuntimeError("Gli XP iniziali non corrispondono alla fixture richiesta.")
    print(json.dumps({"player_id": player_id, "xp": initial_xp, "team": [m["id"] for m in epics]}), flush=True)


def prepare_starter_player():
    # Create the ordinary integration player and its three starter monsters.
    player_id = "integration-player"
    call("players", "POST", "/internal/players", {"player_id": player_id, "display_name": "Integration Tamer"})
    profile = call("players", "GET", f"/players/{player_id}")
    history = call("encounters", "GET", f"/players/{player_id}/encounters")
    if profile["xp"] or history["count"]:
        raise RuntimeError("Ambiente gia usato: eseguire down e ricrearlo prima della suite.")
    collection = call("collection", "POST", f"/players/{player_id}/collection/initialize")
    items = collection["items"]
    if (len(items) != 3 or len({item["id"] for item in items}) != 3
            or any(item["rarity"] != "comune" for item in items)):
        raise RuntimeError("La collezione iniziale non contiene esattamente tre comuni distinti.")
    print(json.dumps({"player_id": player_id, "xp": 0,
                      "team": [item["id"] for item in items]}), flush=True)


def main():
    # Prepare every integration player explicitly through the real service APIs.
    catalog = call("catalog", "GET", "/monsters")["items"]
    prepare_starter_player()
    prepare_player("integration-winner", catalog, epic_count=3, initial_xp=125)
    prepare_player("integration-full", catalog, epic_count=1, initial_xp=125, complete_catalog=True)
    prepare_player("integration-recovery", catalog, epic_count=1, initial_xp=100)


if __name__ == "__main__":
    main()
