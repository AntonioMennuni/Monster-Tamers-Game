# Define component cases and generate Bruno requests and the Postman export.
# Expectations come from game rules, API contracts, and stub fixtures. This
# file prepares the tests but sends no requests and starts no containers.
# Run the tests from generated YAML files with Bruno GUI or CLI.
# Each case declares setup, HTTP request, expected status, and data checks.
# Comments are generated with the files so they remain when the collection is
# updated. Commands are documented in COMANDI_COMPONENT_TESTS.md.
import json
from pathlib import Path

# Paths relative to this file also work when the terminal's current directory changes.
ROOT = Path(__file__).resolve().parents[2]
COLLECTION = Path(__file__).parent / "bruno"
CASES = {}  # Cases grouped by service in Bruno's execution order.


def yaml(value, indent=0):
    # Write dictionaries as readable YAML, including multiline code blocks.
    pad = " " * indent
    if isinstance(value, dict):
        if "method" in value and "url" in value:
            value = dict(value)
            value["headers"] = list(value.get("headers", []))
            if not any(h.get("name", "").lower() == "authorization" for h in value["headers"]):
                value["headers"].append({"name":"Authorization", "value":"Bearer {{accessToken}}"})
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                lines.append(pad + key + ":\n" + yaml(item, indent + 2))
            elif isinstance(item, str) and "\n" in item:
                # |- keeps JavaScript and JSON lines as text instead of YAML keys.
                lines.append(pad + key + ": |-\n" + "\n".join(" " * (indent + 2) + line for line in item.rstrip().split("\n")))
            else:
                lines.append(pad + key + ": " + json.dumps(item, ensure_ascii=False))
        return "\n".join(lines)
    return "\n".join(pad + "-\n" + yaml(item, indent + 2) if isinstance(item, (dict, list))
                     else pad + "- " + json.dumps(item) for item in value)


def add(group, name, method, path, status=200, body=None, checks="", before="", stub=False):
    # Register a case without running it.

    # group/name identify the folder and request; method/path/body describe the call.
    # status and checks define expectations. before prepares variables before sending.
    # stub=True sends the request to the control stub; otherwise it targets the real service.
    CASES.setdefault(group, []).append(dict(name=name, method=method, path=path, status=status,
                                          body=body, checks=checks, before=before, stub=stub))


def start(group):
    # Create a new suite ID and check the service health endpoint.
    # The ID changes on each run, so data from the previous attempt cannot interfere.
    add(group, "Servizio pronto", "GET", "/health", checks='expect(res.body.status).to.equal("ok");',
        before='bru.setVar("playerId", "component-" + Date.now() + "-" + Math.random().toString(16).slice(2, 9));')
    # health allows GET: POST must be rejected with 405 here, not accepted with 200.
    add(group, "Metodo health non supportato", "POST", "/health", 405)


def config(group, name, **settings):
    # Add a command that changes only the stub scenario or failure.
    add(group, name, "POST", "/__configure", body=settings, stub=True,
        checks='expect(res.body.configured).to.equal(true);')


def reset(group, name="Azzera chiamate e stato dello stub", fresh=False):
    # Reset the stub; fresh=True also changes the player for an independent scenario.
    add(group, name, "POST", "/__reset", stub=True, checks='expect(res.body.calls).to.equal(0);',
        before='bru.setVar("playerId", "component-" + Date.now() + "-" + Math.random().toString(16).slice(2, 9));' if fresh else "")


def error(group, name, method, path, code, status=400, body=None):
    # An expected error means the test passed; check both HTTP status and JSON error code.
    add(group, name, method, path, status, body, f'expect(res.body.error).to.equal({json.dumps(code)});')


def catalog_cases():
    # Check the canonical catalog API shared by users and authorized services.
    g = "catalog"
    start(g)
    add(g, "Catalogo pubblico", "GET", "/monsters", checks='''expect(res.body.count).to.equal(40);
expect(res.body.items).to.have.length(40);
expect(res.body.items.filter(m => m.rarity === "comune")).to.have.length(22);
expect(res.body.items.filter(m => m.rarity === "raro")).to.have.length(12);
expect(res.body.items.filter(m => m.rarity === "epico")).to.have.length(6);
// These are presentation metadata; the 40 IDs and distribution remain part of the game data.
expect(new Set(res.body.items.map(m => m.id)).size).to.equal(40);
expect(res.body.items.map(m => m.club_rank).sort((a,b) => a-b)).to.deep.equal(Array.from({length:40}, (_,i) => i+1));
for (const monster of res.body.items) {
  expect(monster.name).to.be.a("string").and.not.to.equal("");
  expect(monster.club).to.be.a("string").and.not.to.equal("");
  expect(monster.club_country).to.be.a("string").and.not.to.equal("");
  expect(monster.club_monogram).to.be.a("string").and.not.to.equal("");
  const expectedRarity = monster.club_rank <= 6 ? "epico" : monster.club_rank <= 18 ? "raro" : "comune";
  expect(monster.rarity).to.equal(expectedRarity);
}''')
    add(g, "Filtro raro pubblico", "GET", "/monsters?rarity=raro", checks='expect(res.body.count).to.equal(12); expect(res.body.items.every(m => m.rarity === "raro")).to.equal(true);')
    error(g, "Rarita non valida pubblico", "GET", "/monsters?rarity=leggendario", "invalid_rarity")
    add(g, "Dettagli Diavolo di Manchester pubblico", "GET", "/monsters/braciacoda", checks='''expect(res.body.id).to.equal("braciacoda");
expect(res.body.name).to.equal("Diavolo di Manchester");
expect(res.body.club).to.equal("Manchester United");
expect(res.body.club_rank).to.equal(24);
expect(res.body.stats).to.deep.equal({forza:95, salute:170, velocita:70, resistenza:260});
expect(res.body.image_url).to.include("braciacoda/image");''')
    error(g, "Mostro assente pubblico", "GET", "/monsters/non-esiste", "monster_not_found", 404)
    # Check the binary format using the headers: a JPEG must not be read as JSON or SVG.
    jpeg_checks = 'expect(res.headers["content-type"]).to.include("image/jpeg"); expect(Number(res.headers["content-length"])).to.be.greaterThan(1000);'
    for monster_id, rarity in (("braciacoda", "comune"), ("leviatano-cremisi", "epico"), ("frostalto", "raro")):
        add(g, f"Immagine JPEG {rarity} pubblico", "GET", f"/monsters/{monster_id}/image", checks=jpeg_checks)
    error(g, "Immagine assente pubblico", "GET", "/monsters/non-esiste/image", "monster_not_found", 404)


def players_cases():
    # Check profiles, cumulative XP, and crossed thresholds in the dedicated test database.
    g, p = "players", "/internal/players/{{playerId}}"
    start(g)
    add(g, "Crea profilo di prova", "POST", "/internal/players", body={"player_id": "{{playerId}}", "display_name": "Component Player"}, checks='expect(res.body.player_id).to.equal(bru.getVar("playerId"));')
    error(g, "Nome vuoto", "POST", "/internal/players", "invalid_name", body={"player_id": "bad-name", "display_name": ""})
    add(g, "Profilo iniziale", "GET", "/players/{{playerId}}", checks='expect(res.body.xp).to.equal(0); expect(res.body.next_reward_at).to.equal(150);')
    error(g, "Profilo assente", "GET", "/players/nonexistent-component-player", "player_not_found", 404)
    error(g, "ID giocatore non valido", "GET", "/players/bad!id", "invalid_player_id")
    # Each tuple contains the encounter ID, outcome, and expected total after Players calculates XP.
    # IDs stay the same on retries to verify duplicate detection.
    events = [("win-1", "win", 50, 50), ("draw-1", "draw", 25, 75), ("loss-1", "loss", 0, 75),
              ("win-2", "win", 50, 125), ("win-3", "win", 50, 175)]
    for identifier, outcome, earned, total in events:
        checks = f'expect(res.body.xp_earned).to.equal({earned}); expect(res.body.xp_after).to.equal({total});'
        if total == 175:
            # Going from 125 to 175 crosses the 150 threshold without landing exactly on it.
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([150]);'
        else:
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([]);'
        add(g, f"{identifier} totale {total} XP", "POST", p + "/xp", body={"encounter_id": identifier, "outcome": outcome}, checks=checks)
    add(g, "Ripetizione XP senza duplicati", "POST", p + "/xp", body={"encounter_id": "win-3", "outcome": "win"}, checks='expect(res.body.xp_after).to.equal(175); expect(res.body.reward_thresholds).to.deep.equal([150]);')
    error(g, "Stesso incontro con esito diverso", "POST", p + "/xp", "event_conflict", 409, {"encounter_id": "win-3", "outcome": "draw"})
    error(g, "Esito non valido", "POST", p + "/xp", "invalid_outcome", body={"encounter_id": "bad", "outcome": "unknown"})
    error(g, "Il chiamante non puo imporre gli XP", "POST", p + "/xp", "invalid_request", body={"encounter_id": "bad", "outcome": "win", "xp_earned": 999})
    error(g, "Accredito senza giocatore", "POST", "/internal/players/nonexistent-component-player/xp", "player_not_found", 404, {"encounter_id": "bad", "outcome": "win"})
    # The second threshold is reached with a draw: eligibility depends on total XP.
    for identifier, outcome, earned, total in [("win-4", "win", 50, 225), ("win-5", "win", 50, 275), ("draw-2", "draw", 25, 300)]:
        checks = f'expect(res.body.xp_after).to.equal({total});'
        if total == 300:
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([300]);'
        else:
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([]);'
        add(g, "Avanzamento a " + str(total), "POST", p + "/xp", body={"encounter_id": identifier, "outcome": outcome}, checks=checks)
    add(g, "Totale cumulativo conservato", "GET", "/players/{{playerId}}", checks='expect(res.body.xp).to.equal(300); expect(res.body.next_reward_at).to.equal(450);')
    # An old event returns its original total and thresholds, even if later encounters
    # have since advanced the player's total.
    add(g, "Ripeti evento passato dopo altri accrediti", "POST", p + "/xp", body={"encounter_id": "win-3", "outcome": "win"}, checks='expect(res.body.xp_after).to.equal(175); expect(res.body.reward_thresholds).to.deep.equal([150]);')
    add(g, "Il vecchio evento non modifica il profilo", "GET", "/players/{{playerId}}", checks='expect(res.body.xp).to.equal(300); expect(res.body.next_reward_at).to.equal(450); expect(res.body).not.to.have.property("pending_rewards");')


def collection_cases():
    # Test Collection with its real MySQL database and a controllable mock Catalog.
    # p is the collection path; upgrade and reward are the internal effects APIs.
    g, p = "collection", "/players/{{playerId}}/collection"
    upgrade = "/internal/players/{{playerId}}/monsters/{{ownedId}}/upgrade"
    reward = "/internal/players/{{playerId}}/rewards"
    start(g)
    reset(g)
    # The stub offers exactly three common monsters at 100: order can vary, but the set must match.
    add(g, "Tre comuni iniziali", "POST", p + "/initialize", 201, checks='''expect(res.body.initialized).to.equal(true); expect(res.body.items).to.have.length(3);
expect(new Set(res.body.items.map(m=>m.id)).size).to.equal(3);
expect(res.body.items.every(m=>m.rarity === "comune")).to.equal(true);
bru.setVar("ownedId",res.body.items[0].id); bru.setVar("starters",JSON.stringify(res.body.items));''')
    add(g, "Inizializzazione ripetuta", "POST", p + "/initialize", checks='expect(res.body.initialized).to.equal(false); expect(res.body.items).to.deep.equal(JSON.parse(bru.getVar("starters")));')
    add(g, "Una sola richiesta al catalogo", "GET", "/__calls", stub=True, checks='expect(res.body).to.have.length(1); expect(res.body[0].path).to.equal("/monsters");')
    add(g, "Leggi collezione", "GET", p, checks='expect(res.body.count).to.equal(3); expect(res.body.items).to.deep.equal(JSON.parse(bru.getVar("starters")));')
    error(g, "ID invalido nella lettura", "GET", "/players/bad!id/collection", "invalid_player_id")
    error(g, "ID invalido inizializzazione", "POST", "/players/bad!id/collection/initialize", "invalid_player_id")
    add(g, "Assegna mostro raro", "POST", reward, 201, {"operation_id": "reward-1", "monster_id": "rare-prize"}, 'expect(res.body.monster.id).to.equal("rare-prize"); expect(res.body.monster.stats.forza).to.equal(120);')
    add(g, "Ritenta stessa consegna", "POST", reward, 201, {"operation_id": "reward-1", "monster_id": "rare-prize"}, 'expect(res.body.monster.id).to.equal("rare-prize");')
    add(g, "Nessun duplicato nella collezione", "GET", p, checks='expect(res.body.count).to.equal(4); expect(res.body.items.filter(m=>m.id === "rare-prize")).to.have.length(1);')
    error(g, "Premio gia posseduto", "POST", reward, "monster_already_owned", 409, {"operation_id": "reward-2", "monster_id": "rare-prize"})
    error(g, "Premio senza operation ID", "POST", reward, "invalid_request", body={"monster_id": "epic-prize"})
    error(g, "ID mostro premio invalido", "POST", reward, "invalid_monster_id", body={"operation_id": "bad", "monster_id": "bad!id"})
    # 100 + 10 = 110. Repeating the same operation_id must leave 110, not reach 120.
    add(g, "Incremento di dieci", "POST", upgrade, body={"operation_id": "upgrade-1", "amount": 10}, checks='expect(res.body.stats).to.deep.equal({forza:110,salute:110,velocita:110,resistenza:110}); bru.setVar("upgradeSnapshot",JSON.stringify(res.body));')
    add(g, "Incremento ripetuto senza raddoppio", "POST", upgrade, body={"operation_id": "upgrade-1", "amount": 10}, checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("upgradeSnapshot")));')
    error(g, "Operation ID con dati diversi", "POST", upgrade, "operation_conflict", 409, {"operation_id": "upgrade-1", "amount": 11})
    error(g, "Incremento negativo", "POST", upgrade, "invalid_amount", body={"operation_id": "bad", "amount": -1})
    error(g, "Incremento booleano", "POST", upgrade, "invalid_amount", body={"operation_id": "bad", "amount": True})
    error(g, "Mostro non posseduto", "POST", "/internal/players/{{playerId}}/monsters/not-owned/upgrade", "owned_monster_not_found", 404, {"operation_id": "bad-owned", "amount": 1})
    batch = "/internal/players/{{playerId}}/upgrades"
    batch_body = {"items": [
        {"operation_id": "batch-1:common-b", "monster_id": "common-b", "amount": 5},
        {"operation_id": "batch-1:common-c", "monster_id": "common-c", "amount": 7},
    ]}
    add(g, "Due potenziamenti in un'unica operazione", "POST", batch, body=batch_body,
        checks='expect(res.body.items).to.have.length(2); expect(res.body.items[0].stats.forza).to.equal(105); expect(res.body.items[1].stats.forza).to.equal(107); bru.setVar("batchSnapshot",JSON.stringify(res.body));')
    add(g, "Ripeti il batch senza duplicare gli incrementi", "POST", batch, body=batch_body,
        checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("batchSnapshot")));')
    error(g, "Batch con operation ID duplicato", "POST", batch, "invalid_request", body={"items": [
        {"operation_id": "duplicate", "monster_id": "common-b", "amount": 1},
        {"operation_id": "duplicate", "monster_id": "common-c", "amount": 1},
    ]})
    add(g, "Applica massimali del comune", "POST", upgrade, body={"operation_id": "cap", "amount": 10000}, checks='expect(res.body.stats).to.deep.equal({forza:200,salute:300,velocita:150,resistenza:500}); expect(res.body.maxed).to.equal(true);')
    add(g, "Incremento zero al massimale", "POST", upgrade, body={"operation_id": "zero", "amount": 0}, checks='expect(res.body.stats).to.deep.equal({forza:200,salute:300,velocita:150,resistenza:500});')
    # Each failure is activated, observed, and then disabled. Initialization must still
    # be possible: a failed attempt must not leave partial data behind.
    for mode in ("error", "invalid_json", "timeout"):
        config(g, "Catalogo controllato " + mode, fault={"target": "catalog", "mode": mode})
        error(g, "Dipendenza " + mode, "POST", "/players/{{playerId}}-" + mode + "/collection/initialize", "catalog_unavailable", 502)
        config(g, "Ripristina catalogo " + mode, fault=None)
        add(g, "Riprova inizializzazione " + mode, "POST", "/players/{{playerId}}-" + mode + "/collection/initialize", 201, checks='expect(res.body.initialized).to.equal(true); expect(res.body.items).to.have.length(3);')


def encounters_cases():
    # Test Encounters and its MySQL database, replacing its three HTTP dependencies with the stub.
    g, p = "encounters", "/players/{{playerId}}"
    start(g)
    reset(g)
    add(g, "Modalita disponibili", "GET", "/encounter-options", checks='expect(res.body.items.map(i=>i.label)).to.deep.equal(["1v1","2v2","3v3"]);')
    add(g, "Salva bozza vuota", "PUT", p + "/team", body={"monster_ids": []}, checks='expect(res.body.valid).to.equal(false);')
    error(g, "Bozza vuota non puo combattere", "POST", p + "/encounters", "invalid_team", body={"request_id": "empty"})
    for label, ids in [("non posseduto", ["not-owned"]), ("duplicati", ["common-a", "common-a"]), ("oltre tre", ["common-a", "common-b", "common-c", "enemy-a"])]:
        error(g, "Squadra " + label, "PUT", p + "/team", "invalid_team", body={"monster_ids": ids})
    add(g, "Salva due mostri", "PUT", p + "/team", body={"monster_ids": ["common-a", "common-b"]}, checks='expect(res.body.valid).to.equal(true); expect(res.body.items).to.have.length(2);')
    add(g, "Leggi squadra salvata", "GET", p + "/team", checks='expect(res.body.monster_ids).to.deep.equal(["common-a","common-b"]);')
    error(g, "Esito non accettato dal client", "POST", p + "/encounters", "invalid_request", body={"request_id": "bad", "outcome": "win"})
    # Two owned monsters at 100 against two at 50: 200 vs. 100, +50 XP, and +10 per common monster.
    add(g, "Vittoria 2v2 punteggio e XP", "POST", p + "/encounters", 201, {"request_id": "win"}, '''expect(res.body.status).to.equal("completed"); expect(res.body.outcome).to.equal("win");
expect(res.body.player_score).to.equal(200); expect(res.body.opponent_score).to.equal(100); expect(res.body.xp_earned).to.equal(50);
expect(res.body.upgrades.map(u=>u.amount)).to.deep.equal([10,10]);
expect(res.body.opponent_team).to.have.length(2); expect(new Set(res.body.opponent_team.map(m=>m.id)).size).to.equal(2);
expect(res.body.opponent_team.every(m=>!['common-a','common-b'].includes(m.id))).to.equal(true);
bru.setVar("encounterId",res.body.encounter_id); bru.setVar("encounterSnapshot",JSON.stringify(res.body));''')
    # The stub's log verifies collaboration: Encounters reporting success is not enough.
    add(g, "Controlla chiamate XP e potenziamenti", "GET", "/__calls", stub=True, checks='''const events=res.body.filter(c=>c.path.endsWith("/xp")); expect(events).to.have.length(1); expect(events[0].body.outcome).to.equal("win"); expect(events[0].body).not.to.have.property("xp_earned");
expect(events[0].body.encounter_id).to.equal(bru.getVar("encounterId"));
const upgrades=res.body.filter(c=>c.path.endsWith("/upgrades")); expect(upgrades).to.have.length(1); expect(upgrades[0].body.items).to.have.length(2); expect(upgrades[0].body.items.every(i=>i.amount===10)).to.equal(true);
bru.setVar("callCount",res.body.length);''')
    add(g, "Ripeti stesso incontro", "POST", p + "/encounters", body={"request_id": "win"}, checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));')
    add(g, "Ripetizione non chiama dipendenze", "GET", "/__calls", stub=True, checks='expect(res.body).to.have.length(bru.getVar("callCount"));')
    add(g, "Storico e snapshot originali", "GET", p + "/encounters", checks='expect(res.body.count).to.equal(1); expect(res.body.items[0].player_team[0].stats.forza).to.equal(100);')
    add(g, "Dettagli incontro", "GET", p + "/encounters/{{encounterId}}", checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));')
    add(g, "Ultimo incontro", "GET", p + "/encounters/current", checks='expect(res.body.encounter_id).to.equal(bru.getVar("encounterId"));')
    add(g, "Resolve gia completato", "POST", p + "/encounters/{{encounterId}}/resolve", body={}, checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));')
    error(g, "Incontro di altro giocatore", "GET", "/players/other-component-player/encounters/{{encounterId}}", "encounter_not_found", 404)
    error(g, "Nessun incontro corrente", "GET", "/players/other-component-player/encounters/current", "encounter_not_found", 404)
    error(g, "Limite pagina invalido", "GET", p + "/encounters?limit=0", "invalid_pagination")
    error(g, "Resolve incontro inesistente", "POST", p + "/encounters/missing/resolve", "encounter_not_found", 404, {})
    add(g, "Rimuovi mostri e conserva uno", "PUT", p + "/team", body={"monster_ids": ["common-c"]}, checks='expect(res.body.items).to.have.length(1);')
    config(g, "Avversario per pareggio", outcome="draw")
    add(g, "Pareggio 1v1", "POST", p + "/encounters", 201, {"request_id": "draw"}, 'expect(res.body.outcome).to.equal("draw"); expect(res.body.xp_earned).to.equal(25); expect(res.body.upgrades).to.have.length(0);')
    config(g, "Avversario per sconfitta", outcome="loss")
    add(g, "Sconfitta 1v1", "POST", p + "/encounters", 201, {"request_id": "loss"}, 'expect(res.body.outcome).to.equal("loss"); expect(res.body.xp_earned).to.equal(0); expect(res.body.upgrades).to.have.length(0);')
    add(g, "Salva tre mostri", "PUT", p + "/team", body={"monster_ids": ["common-a", "common-b", "common-c"]}, checks='expect(res.body.items).to.have.length(3);')
    config(g, "Avversari per 3v3", outcome="win")
    # The first two monsters are now worth 110 and the third 100: 320 vs. 150; difference 170, 10% = 17.
    add(g, "Vittoria 3v3 con statistiche aggiornate", "POST", p + "/encounters", 201, {"request_id": "three"}, 'expect(res.body.player_score).to.equal(320); expect(res.body.opponent_score).to.equal(150); expect(res.body.upgrades.map(u=>u.amount)).to.deep.equal([17,17,17]);')
    for mode, code, status in [("error", "stub_failure", 502), ("invalid_json", "upstream_unavailable", 502), ("timeout", "upstream_timeout", 504)]:
        config(g, "Catalogo controllato " + mode, fault={"target": "catalog", "mode": mode})
        error(g, "Catalogo " + mode, "POST", p + "/encounters", code, status, {"request_id": "bad-" + mode})
        config(g, "Ripristina dopo " + mode, fault=None)
    # The monster is delivered, but the stub delays its response beyond the timeout.
    # Recovery must confirm the same reward, not draw a new one or apply upgrades twice.
    reset(g, "Nuovo giocatore per premio e risposta persa", fresh=True)
    config(g, "Premio epico e perdita risposta consegna", outcome="reward", initial_xp=100, fault={"target": "reward", "mode": "lost_reply"})
    add(g, "Squadra per prova recupero", "PUT", p + "/team", body={"monster_ids": ["common-a"]}, checks='expect(res.body.valid).to.equal(true);')
    add(g, "Risposta persa dopo consegna", "POST", p + "/encounters", 202, {"request_id": "recover"}, '''expect(res.body.status).to.equal("pending"); expect(res.body.last_error.error).to.equal("upstream_timeout");
expect(res.body.rewards[0].monster.id).to.equal("enemy-a"); expect(res.body.rewards[0].monster.rarity).to.equal("epico");
bru.setVar("encounterId",res.body.encounter_id); bru.setVar("rewardSnapshot",JSON.stringify(res.body.rewards));''')
    error(g, "Incontro nuovo bloccato durante recupero", "POST", p + "/encounters", "encounter_pending", 409, {"request_id": "other"})
    error(g, "Squadra bloccata durante recupero", "PUT", p + "/team", "encounter_pending", 409, {"monster_ids": []})
    add(g, "Riprendi stesso risultato", "POST", p + "/encounters/{{encounterId}}/resolve", body={}, checks='expect(res.body.status).to.equal("completed"); expect(res.body.xp_after).to.equal(150); expect(res.body.rewards).to.deep.equal(JSON.parse(bru.getVar("rewardSnapshot")));')
    add(g, "Nessun effetto duplicato nello stub", "GET", "/__state", stub=True, checks='expect(res.body.xp).to.equal(150); expect(res.body.xp_event_count).to.equal(1); expect(res.body.effect_count).to.equal(2); expect(res.body.owned).to.have.length(4); expect(res.body.owned.find(m=>m.id==="common-a").stats.forza).to.equal(105);')
    # Another independent scenario: 125 + 25 = 150 XP, but there are no monsters to add.
    reset(g, "Nuovo giocatore con catalogo completo", fresh=True)
    config(g, "Tutti i mostri gia posseduti", catalog_owned=True, initial_xp=125)
    add(g, "Squadra a catalogo completo", "PUT", p + "/team", body={"monster_ids": ["common-a"]})
    add(g, "Premio esaurito dopo pareggio", "POST", p + "/encounters", 201, {"request_id": "full-catalog"}, 'expect(res.body.outcome).to.equal("draw"); expect(res.body.xp_after).to.equal(150); expect(res.body.rewards[0].status).to.equal("exhausted"); expect(res.body.rewards[0].monster).to.equal(null);')
    add(g, "Nessuna consegna a catalogo completo", "GET", "/__calls", stub=True, checks='expect(res.body.filter(c=>c.path.endsWith("/rewards"))).to.have.length(0);')


def explain_case(case):
    # Describe the case purpose and expectation without changing the request or assertions.
    status_notes = {
        200: "Expected HTTP 200: the request is handled successfully.",
        201: "Expected HTTP 201: the service created a resource or returned the receipt for this operation.",
        202: "Expected HTTP 202: the result is saved, but its effects still need to be completed.",
        400: "Expected HTTP 400: the service rejects input that violates its contract or rules.",
        404: "Expected HTTP 404: the requested player resource or catalog item does not exist.",
        405: "Expected HTTP 405: health allows GET, so this POST must be rejected.",
        409: "Expected HTTP 409: the request conflicts with an operation or state already recorded.",
        502: "Expected HTTP 502: a dependency failed or returned a response the service cannot use.",
        504: "Expected HTTP 504: the dependency did not respond before the service timeout.",
    }
    details = {
        "Vittoria 2v2 punteggio e XP": "Fixture: two owned monsters at 100 face two opponents at 50. Scores are 200 and 100, awarding 50 XP and +10 upgrades.",
        "Vittoria 3v3 con statistiche aggiornate": "Owned monsters score 110, 110, and 100: 320 total against 150. Ten percent of the 170-point difference is 17 per common monster.",
        "Pareggio 1v1": "The common-c monster and opponent both score 100: a draw, 25 XP, and no upgrades.",
        "Sconfitta 1v1": "The owned monster scores 100 against 150: a loss, zero XP, and no upgrades.",
        "Risposta persa dopo consegna": "The stub adds the reward, then times out the response. US-14 keeps the choice and retries delivery with the same operation_id.",
        "Riprendi stesso risultato": "Reuse the pending encounter ID. The outcome and reward must remain unchanged while missing effects are completed.",
        "Nessun effetto duplicato nello stub": "Expected: 150 XP, one credit, one upgrade, and one delivery; no second Players credit, four owned monsters, and common-a strength 105.",
        "Premio esaurito dopo pareggio": "125 + 25 reaches 150 XP. All catalog monsters are already owned, so the reward is marked exhausted without adding a monster.",
        "Nessuna consegna a catalogo completo": "The log must contain no POST /rewards; US-14 records the exhausted catalog locally.",
        "Ripetizione non chiama dipendenze": "The completed result is already in the Encounters database, so the number of stub calls must remain unchanged.",
        "Controlla chiamate XP e potenziamenti": "Inspect the stub log: success requires correct downstream calls, not only a positive client response.",
        "Storico e snapshot originali": "History must preserve the stats used in battle, even after owned monsters are upgraded.",
        "Tre comuni iniziali": "The stub offers exactly three distinct common monsters at 100. Save an ID and the initial collection for later cases.",
        "Una sola richiesta al catalogo": "The first initialization queries the stub; the second recognizes the created data and does not query again.",
        "Incremento di dieci": "All stats start at 100 and must be 110 after +10. Save the response to compare with the retry.",
        "Incremento ripetuto senza raddoppio": "The same operation_id and data must return the earlier receipt: values stay at 110 instead of reaching 120.",
        "Applica massimali del comune": "A very large upgrade must stop at the caps: strength 200, health 300, speed 150, stamina 500.",
        "win-3 totale 175 XP": "Going from 125 to 175 crosses the 150 threshold: Players returns [150], although 175 is not a multiple of 150.",
        "Ripetizione XP senza duplicati": "Retry the same encounter: total remains 175 with threshold [150], without another credit.",
        "Avanzamento a 300": "The draw takes the total from 275 to 300; Players returns the new threshold [300].",
        "Totale cumulativo conservato": "XP remains 300 after credits and the next threshold is 450; Players does not track reward-delivery status.",
    }
    notes = ["Purpose: verify the behavior covered by this test case.", status_notes[case["status"]]]
    if case["stub"]:
        notes.append("Target: test stub. This request configures the scenario or inspects simulated calls and effects.")
    else:
        notes.append("Target: the real microservice under test, reached directly without the Gateway.")
    if case["name"] in details:
        notes.append(details[case["name"]])
    if case["path"] == "/__reset":
        notes.append("Only stub memory is reset; the component database remains separate and is not deleted.")
    if case["path"] == "/__configure":
        notes.append("The body selects controlled responses or failures; subsequent requests should observe this scenario.")
    if case["name"].startswith("Riprova inizializzazione"):
        notes.append("After recovery, the service must initialize successfully; the failed attempt must not leave a partial collection.")
    if case["before"]:
        notes.append("Setup: generate a new playerId in memory and reuse it in later requests in the sequence.")
    if "bru.getVar" in case["checks"] or "{{playerId}}" in case["path"]:
        notes.append("Run cases in numeric order: IDs and snapshots come from earlier requests in this folder.")
    return "\n".join(notes)


def comment_script(code, preparation=False):
    # Add JavaScript comments only; leave every original statement unchanged.
    lines = ["// Prepare variables before sending the request." if preparation
             else "// Check the response: expect compares received data with the case expectations."]
    for line in code.splitlines():
        if "bru.setVar(" in line:
            lines.append("// Keep values in memory for later requests without changing the environment files on disk.")
        if "JSON.stringify(" in line:
            lines.append("// Serialize a copy of the result so later responses can be compared with this snapshot.")
        if "JSON.parse(" in line:
            lines.append("// Rebuild the saved snapshot; deep.equal compares contents, not object identity.")
        elif ".deep.equal(" in line:
            lines.append("// Compare the full contents of lists or objects, including values and element order.")
        if ".filter(" in line:
            lines.append("// filter selects only monsters or calls that match the specified condition.")
        if ".find(" in line:
            lines.append("// find retrieves the specific item to check in the result or stub log.")
        if "new Set(" in line:
            lines.append("// Set removes duplicates; its size verifies that the IDs are distinct.")
        if ".every(" in line:
            lines.append("// every must return true: the condition must hold for every list item.")
        if ".map(" in line:
            lines.append("// map extracts relevant fields from the list for comparison with expected values.")
        if ".to.have.length(" in line:
            lines.append("// Check the number of resources or calls as well as individual values.")
        lines.append(line)
    return "\n".join(lines)


def request_yaml(document, explanation):
    # Add explanations as YAML comments without adding fields executed by Bruno.
    import textwrap
    lines = []
    for paragraph in explanation.splitlines():
        lines.extend("# " + line for line in textwrap.wrap(paragraph, width=100))
    sections = {
        "info:": "Request name and sequence position: seq sets the request order.",
        "http:": "Request to send: {{...}} variables are replaced with values from the environment or sequence.",
        "runtime:": "Assertions and scripts run by Bruno. An HTTP error is expected when it matches the expectation.",
        "settings:": "Encode the URL correctly before sending.",
    }
    for line in yaml(document).splitlines():
        if line in sections:
            lines.extend(["", "# " + sections[line]])
        lines.append(line)
    return "\n".join(lines) + "\n"


def generate():
    # Produce files for Bruno GUI/CLI and equivalent descriptions for Postman.
    # mkdir(exist_ok=True) allows an already generated collection to be updated.
    COLLECTION.mkdir(parents=True, exist_ok=True)
    (COLLECTION / "opencollection.yml").write_text("# Collection metadata; requests are in the YAML files in each folder.\n" + yaml({"opencollection": "1.0.0", "info": {"name": "Monster Tamers - test API", "version": "1"}, "bundled": False}) + "\n", encoding="utf-8")
    environments = COLLECTION / "environments"
    environments.mkdir(exist_ok=True)
    postman_folders = []
    ports = {"catalog": (5101, None), "collection": (5102, 5202), "players": (5103, None), "encounters": (5104, 5204)}
    for group, cases in CASES.items():
        folder = COLLECTION / group
        folder.mkdir(exist_ok=True)
        # These folders contain files generated from the definitions above.
        # Remove stale YAML files when a case is renamed or deleted; otherwise
        # Bruno would run an outdated request.
        expected_names = {f"{index:02d} {case['name']}.yml" for index, case in enumerate(cases, 1)}
        for previous in folder.glob("*.yml"):
            if previous.name not in expected_names:
                previous.unlink()
        port, stubport = ports[group]
        # The GUI runs on the host and uses localhost. The runner is on the
        # Compose network and reaches containers by their service names.
        for suffix in ("component", "docker"):
            variables = [{"name": "baseUrl", "value": f"https://localhost:{port}" if suffix == "component" else "https://service:5000"}]
            if stubport:
                variables.append({"name": "stubUrl", "value": f"https://localhost:{stubport}" if suffix == "component" else "https://dependencies:5000"})
            # The GUI receives the offline token; the runner reads it from the secret.
            variables.append({"name": "accessToken", "value": ""})
            environment_note = "# Bruno GUI environment on the host; use ports published by the test project only.\n" if suffix == "component" else "# Docker runner environment; use container names on the isolated component network.\n"
            (environments / f"{group}-{suffix}.yml").write_text(environment_note + "# baseUrl points to the real service; stubUrl, when present, points to its controllable HTTP substitute.\n" + yaml({"name": group + "-" + suffix, "variables": variables}) + "\n", encoding="utf-8")
        exported = []
        for index, case in enumerate(cases, 1):
            # The same description appears in the YAML comments and Postman export.
            explanation = explain_case(case)
            url = ("{{stubUrl}}" if case["stub"] else "{{baseUrl}}") + case["path"]
            http = {"method": case["method"], "url": url, "auth": "inherit"}
            if case["body"] is not None:
                http["body"] = {"type": "json", "data": json.dumps(case["body"], indent=2)}
            # Each case checks the HTTP status. Scripts add comparisons for response data.
            runtime = {"assertions": [{"expression": "res.status", "operator": "eq", "value": str(case["status"])}]}
            scripts = []
            if case["before"]:
                scripts.append({"type": "before-request", "code": comment_script(case["before"], preparation=True)})
            if case["checks"]:
                scripts.append({"type": "tests", "code": "test(" + json.dumps(case["name"]) + ", function () {\n" + comment_script(case["checks"]) + "\n});"})
            if scripts:
                runtime["scripts"] = scripts
            document = {"info": {"name": case["name"], "type": "http", "seq": index}, "http": http, "runtime": runtime, "settings": {"encodeUrl": True}}
            # The numeric prefix makes the order visible in the file list.
            (folder / f"{index:02d} {case['name']}.yml").write_text(request_yaml(document, explanation), encoding="utf-8")
            def convert(code):
    # Translate only the client APIs; keep assertions and expected values unchanged.
                return code.replace('res.headers["content-type"]', 'pm.response.headers.get("Content-Type")').replace('res.headers["content-length"]', 'pm.response.headers.get("Content-Length")').replace("bru.setVar(", "pm.collectionVariables.set(").replace("bru.getVar(", "pm.collectionVariables.get(").replace("res.body", "pm.response.json()").replace("expect(", "pm.expect(")
            # JSON does not allow free-standing comments: use descriptions and script comments.
            req = {"method": case["method"], "url": url, "description": explanation, "header": [{"key": "Content-Type", "value": "application/json"}]}
            if case["body"] is not None:
                req["body"] = {"mode": "raw", "raw": json.dumps(case["body"])}
            tests = '// This case expects the listed status; 400 or 202 can also mean the test passed.\n' + f'pm.test("HTTP {case["status"]}", function() {{ pm.response.to.have.status({case["status"]}); }});'
            if case["checks"]:
                # Read JPEG headers without trying to decode the body as JSON.
                checks = convert(comment_script(case["checks"])).replace("String(pm.response.json())", "pm.response.text()")
                tests += '\npm.test(' + json.dumps(case["name"]) + ', function(){\n' + checks + '\n});'
            events = [{"listen": "test", "script": {"type": "text/javascript", "exec": tests.splitlines()}}]
            if case["before"]:
                events.insert(0, {"listen": "prerequest", "script": {"type": "text/javascript", "exec": convert(comment_script(case["before"], preparation=True)).splitlines()}})
            exported.append({"name": f"{index:02d} {case['name']}", "request": req, "event": events})
        # In the export, each folder sets its component's ports before sending requests.
        set_urls = f'pm.variables.set("baseUrl", "https://localhost:{port}");' + (f' pm.variables.set("stubUrl", "https://localhost:{stubport}");' if stubport else "")
        postman_folders.append({"name": group, "event": [{"listen": "prerequest", "script": {"type": "text/javascript", "exec": [set_urls]}}], "item": exported})
    destination = ROOT / "docs" / "tests"
    destination.mkdir(parents=True, exist_ok=True)
    export = {"info": {"name": "Monster Tamers - component tests", "description": "Tests individual services with dedicated databases and HTTP dependencies replaced by stubs where needed. Request descriptions explain setup and expected results.", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"}, "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}]}, "variable": [{"key": "accessToken", "value": ""}], "item": postman_folders}
    (destination / "component.postman_collection.json").write_text(json.dumps(export, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({group: len(cases) for group, cases in CASES.items()}))


if __name__ == "__main__":
    # Register cases before writing files; no tests are run here.
    catalog_cases()
    players_cases()
    collection_cases()
    encounters_cases()
    generate()
