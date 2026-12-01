"""Sostituto HTTP controllabile delle dipendenze dei test di componente.

Non e' un microservizio del gioco e non compare nel Compose applicativo.
Registra le richieste ricevute e puo' rispondere con errori o ritardi scelti dal test. 
Il servizio sotto prova rimane quello reale: non vengono sostituite le sue regole o il suo database.
"""
import copy
import os
import threading
import time

from flask import Flask, Response, jsonify, request

app = Flask(__name__)
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")
# Flask puo gestire piu richieste contemporanee, soprattutto durante i timeout.
# Il lock protegge le strutture condivise; RLock permette allo stesso thread di rientrare.
lock = threading.RLock()
calls = []  # Registro delle chiamate HTTP ricevute dal servizio sotto prova.
state = {}  # Dati simulati: mostri, XP, operazioni gia applicate e configurazione del guasto.


def monster(identifier, rarity="comune", value=100):
    """Prepara una scheda fittizia completa nel formato JSON atteso dai servizi."""
    return {"id": identifier, "name": identifier.title(), "rarity": rarity,
            "stats": {key: value for key in ("forza", "salute", "velocita", "resistenza")},
            "image_url": "http://example.invalid/" + identifier + ".svg"}


def reset():
    """Ripristina fixture, XP, ricevute e chiamate: ogni scenario riparte da dati noti."""
    with lock:
        calls.clear()
        state.clear()
        state.update(outcome="win", initial_xp=0, fault=None,
                     catalog_owned=False, xp=0, xp_events={}, effects={}, owned={
                         m["id"]: m for m in [monster("common-a"), monster("common-b"), monster("common-c")]
                     })


def collection_catalog():
    """Tre comuni a 100 piu due premi: scegliere tre comuni da tre candidati produce un insieme certo."""
    return [monster("common-a"), monster("common-b"), monster("common-c"),
            monster("rare-prize", "raro", 120), monster("epic-prize", "epico", 150)]


def encounter_catalog():
    """Restituisce avversari controllati per rendere ripetibili vittoria, pareggio e sconfitta."""
    # Catalogo identico alla collezione: serve a provare l'assenza di premi disponibili.
    if state["catalog_owned"]:
        return copy.deepcopy(list(state["owned"].values()))
    # I mostri del giocatore partono da 100. Avversari a 50/100/150
    # producono l'esito desiderato attraverso le VERE regole di Incontri.
    value = {"win": 50, "draw": 100, "loss": 150, "reward": 50}[state["outcome"]]
    # Un solo epico disponibile rende certa la scelta del premio nello scenario reward.
    rarity = "epico" if state["outcome"] == "reward" else "comune"
    count = 1 if state["outcome"] == "reward" else 3
    return [monster("enemy-" + letter, rarity, value) for letter in "abc"[:count]]


reset()


@app.get("/health")
def health():
    """Indica che lo stub e pronto, senza aggiungere una chiamata al registro del test."""
    return jsonify(status="ok")


@app.post("/__reset")
def reset_endpoint():
    """Comando del test che azzera solo lo stub; non modifica il database del servizio provato."""
    reset()
    return jsonify(calls=0)


@app.post("/__configure")
def configure():
    """Imposta lo scenario e il guasto richiesti dal test; accetta le fixture controllate della suite."""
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
    """Permette a Bruno di verificare quali richieste il servizio ha inviato alle dipendenze."""
    with lock:
        # Copiamo i dati mentre sono protetti: altre richieste non cambiano la risposta in costruzione.
        return jsonify(copy.deepcopy(calls))


@app.get("/__state")
def inspect_state():
    """Espone gli effetti simulati, utili per controllare che i tentativi ripetuti non li duplichino."""
    with lock:
        return jsonify(xp=state["xp"], xp_event_count=len(state["xp_events"]),
                       effect_count=len(state["effects"]), owned=list(state["owned"].values()))


@app.before_request
def record_and_fault():
    """Prima della risposta registra la chiamata e applica il guasto selezionato, se presente."""
    # Comandi di controllo e health non sono chiamate applicative e non vanno contati.
    if request.path.startswith("/__") or request.path == "/health":
        return
    with lock:
        calls.append({"method": request.method, "path": request.path,
                      "body": request.get_json(silent=True), "query": request.args.to_dict()})
        # Identifichiamo quale dipendenza simulata deve subire il guasto.
        target = ("catalog" if request.path.startswith("/monsters") else
                  "xp" if request.path.endswith("/xp") else
                  "upgrade" if request.path.endswith("/upgrade") else
                  "reward" if request.path.endswith("/rewards") else "profile")
        fault = copy.deepcopy(state["fault"])
        if not fault or fault["target"] != target:
            return
        if fault["mode"] == "lost_reply":
            # Lasciamo eseguire la consegna e ritardiamo SOLO la risposta finale.
            # Il guasto viene consumato subito: il tentativo successivo puo ricevere conferma.
            request.environ["stub.lost_reply"] = True
            state["fault"] = None
            return
    # Attendiamo fuori dal lock, cosi lo stub puo ancora rispondere ad altre richieste.
    # Il ritardo di 2 secondi supera il timeout di 0,4 secondi dei Compose di prova.
    if fault["mode"] == "timeout":
        time.sleep(2)
        return jsonify(error="stub_timeout", message="Deliberately slow dependency"), 503
    # HTTP 200 non basta: il servizio deve accorgersi che il contenuto non e JSON valido.
    if fault["mode"] == "invalid_json":
        return Response("not-json", content_type="text/plain")
    return jsonify(error="stub_failure", message="Deliberate dependency failure"), 503


@app.after_request
def lose_reply(response):
    """Ritarda una risposta dopo aver eseguito l'effetto, simulando la perdita della conferma."""
    if request.environ.get("stub.lost_reply"):
        time.sleep(2)
    return response


@app.get("/monsters")
def catalog():
    # Collezione usa un catalogo fisso per assegnare i tre comuni iniziali.
    # Incontri usa invece gli avversari definiti dallo scenario configurato.
    """Espone il catalogo fittizio adatto al servizio che stiamo provando."""
    import os
    with lock:
        items = collection_catalog() if os.environ.get("STUB_ROLE") == "catalog" else encounter_catalog()
    return jsonify(items=items, count=len(items))


@app.get("/monsters/<monster_id>")
def catalog_details(monster_id):
    """Fornisce una scheda nota oppure 404, senza consultare il Catalogo reale."""
    item = next((m for m in collection_catalog() if m["id"] == monster_id), None)
    return (jsonify(item), 200) if item else (jsonify(error="monster_not_found", message="Unknown fixture monster"), 404)


@app.get("/players/<player_id>")
def profile(player_id):
    """Sostituisce la lettura del profilo: restituisce il giocatore e gli XP dello scenario."""
    return jsonify(player_id=player_id, display_name="Component Player", xp=state["xp"],
                   next_reward_at=(state["xp"] // 150 + 1) * 150)


@app.get("/players/<player_id>/collection")
def collection(player_id):
    """Sostituisce la lettura dei mostri posseduti, con le eventuali modifiche simulate."""
    with lock:
        items = copy.deepcopy(list(state["owned"].values()))
    return jsonify(player_id=player_id, items=items, count=len(items))


@app.post("/internal/players/<player_id>/monsters/<monster_id>/upgrade")
def upgrade(player_id, monster_id):
    """Simula l'applicazione dell'incremento una sola volta per operation_id."""
    body = request.get_json()
    key = body["operation_id"]
    with lock:
        # La ricevuta rende il tentativo ripetuto innocuo: restituiamo il vecchio risultato.
        if key not in state["effects"]:
            item = state["owned"][monster_id]
            item["stats"] = {k: v + body["amount"] for k, v in item["stats"].items()}
            state["effects"][key] = {"player_id": player_id, "monster_id": monster_id,
                                     "amount": body["amount"], "stats": copy.deepcopy(item["stats"]), "maxed": False}
        return jsonify(state["effects"][key])


@app.post("/internal/players/<player_id>/upgrades")
def upgrade_batch(player_id):
    """Simula il batch di Collezione conservando una ricevuta per ogni mostro."""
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
        # Aggiorniamo lo stato soltanto dopo aver validato l'intero batch.
        for key, monster, result in pending:
            monster["stats"] = copy.deepcopy(result["stats"])
            state["effects"][key] = copy.deepcopy(result)
        return jsonify(player_id=player_id, items=results), 200


@app.post("/internal/players/<player_id>/xp")
def xp(player_id):
    """Simula XP cumulativi, soglie attraversate e richieste ripetute senza doppio accredito."""
    body = request.get_json()
    key = body["encounter_id"]
    # Lo stub riproduce il contratto di Giocatori: riceve l'esito e calcola i punti.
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
    """Simula la consegna del mostro; lo stesso operation_id restituisce la ricevuta precedente."""
    body = request.get_json()
    key = body["operation_id"]
    with lock:
        # La ricevuta rende il tentativo ripetuto innocuo: restituiamo il vecchio risultato.
        if key not in state["effects"]:
            item = next(m for m in encounter_catalog() if m["id"] == body["monster_id"])
            state["owned"][item["id"]] = item
            state["effects"][key] = {"player_id": player_id, "monster": item}
        return jsonify(state["effects"][key]), 201


# Lo stub deve gestire richieste concorrenti anche mentre una risposta viene ritardata.
if __name__ == "__main__":
    # Ascolto nel container isolato di prova; la porta host e limitata a localhost.
    app.run(host="0.0.0.0", port=5000, threaded=True,  # nosec B104
            ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))
