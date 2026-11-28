"""Crea dati iniziali ripetibili chiamando le API dei microservizi reali.

Questa e la preparazione delle prove: le richieste di verifica passano poi tutte
dal Gateway. Non importiamo regole applicative, non usiamo stub e non scriviamo
SQL. L'ambiente deve avere database nuovi: il controllo iniziale impedisce di
confondere i progressi di un'esecuzione precedente con i dati attesi.
"""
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
    """Login della preparazione; i progressi continuano a passare solo da API reali."""
    password = Path("/run/secrets/test-admin-password").read_text(encoding="utf-8").strip()
    data = urlencode({"grant_type":"password", "username":"security-admin", "password":password}).encode()
    login = Request("https://auth:5000/token", data=data, headers={"Content-Type":"application/x-www-form-urlencoded"})
    # URL HTTPS costante del nostro Auth, senza schemi scelti da input esterni.
    with urlopen(login, timeout=30, context=TLS_CONTEXT) as response:  # nosec B310
        return json.load(response)["access_token"]

TOKEN = None
EPIC_CAPS = {"forza": 600, "salute": 750, "velocita": 500, "resistenza": 1000}


def call(service, method, path, body=None):
    """Invia una richiesta vera; uno stato inatteso interrompe subito la preparazione."""
    global TOKEN
    if TOKEN is None: TOKEN = fixture_token()
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(URLS[service] + path, data=data, method=method,
                      headers={"Content-Type": "application/json", "Authorization":"Bearer " + TOKEN})
    try:
        # Il prefisso proviene dalla tabella HTTPS costante URLS; path e una fixture locale.
        with urlopen(request, timeout=15, context=TLS_CONTEXT) as response:  # nosec B310
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Preparazione fallita: {service} {method} {path}: "
                           f"HTTP {exc.code} {exc.read().decode('utf-8')}") from exc


def score(stats):
    """Calcolo indipendente della media pesata, con i mezzi arrotondati verso l'alto."""
    total = sum(stats[key] * weight for key, weight in
                (("forza", 7), ("salute", 6), ("velocita", 3), ("resistenza", 5)))
    return (2 * total + 21) // 42


def prepare_player(player_id, catalog, epic_count, initial_xp, complete_catalog=False):
    """Prepara un giocatore forte per garantire vittorie senza fissare gli avversari."""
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

    # L'avversario resta casuale e proviene dal catalogo reale. Ogni epico scelto
    # viene portato sopra il massimo punteggio iniziale del catalogo. Una squadra
    # di questi epici vince quindi qualunque estrazione di pari dimensione.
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

    # Sono accrediti di preparazione, non incontri della suite: permettono di
    # partire da 125 XP (attraversamento 150) o da 100 XP (recupero dopo guasto).
    events = [("win", 50), ("win", 50)] + ([("draw", 25)] if initial_xp == 125 else [])
    for index, (outcome, earned) in enumerate(events):
        result = call("players", "POST", f"/internal/players/{player_id}/xp",
                      {"encounter_id": f"fixture-{index}", "outcome": outcome, "xp_earned": earned})
    if result["xp_after"] != initial_xp or result["reward_thresholds"]:
        raise RuntimeError("Gli XP iniziali non corrispondono alla fixture richiesta.")
    print(json.dumps({"player_id": player_id, "xp": initial_xp, "team": [m["id"] for m in epics]}), flush=True)


def prepare_starter_player():
    """Creates the ordinary integration player and its three starter monsters."""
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
    """Prepares all integration players explicitly through the real service APIs."""
    catalog = call("catalog", "GET", "/monsters")["items"]
    prepare_starter_player()
    prepare_player("integration-winner", catalog, epic_count=3, initial_xp=125)
    prepare_player("integration-full", catalog, epic_count=1, initial_xp=125, complete_catalog=True)
    prepare_player("integration-recovery", catalog, epic_count=1, initial_xp=100)


if __name__ == "__main__":
    main()
