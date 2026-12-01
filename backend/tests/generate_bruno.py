"""Definisce i casi di componente e genera le richieste Bruno e l'export Postman.

Le attese derivano dalle regole di gioco, dai contratti API e dalle fixture dello
stub. Questo file prepara i test, ma non invia richieste e non avvia container.
Per eseguire i test si usano i file YAML generati, tramite Bruno GUI o CLI.

Ogni caso dichiara preparazione, richiesta HTTP, stato atteso e controlli sui
dati. I commenti vengono generati insieme ai file, per conservarli anche quando
si aggiorna la collezione. I comandi sono descritti in COMANDI_COMPONENT_TESTS.md.
"""
import json
from pathlib import Path

# Percorsi relativi a questo file: funzionano anche cambiando cartella nel terminale.
ROOT = Path(__file__).resolve().parents[2]
COLLECTION = Path(__file__).parent / "bruno"
CASES = {}  # Casi raggruppati per servizio, nell'ordine in cui Bruno deve eseguirli.


def yaml(value, indent=0):
    """Scrive i dizionari come YAML leggibile, compresi i blocchi di codice su piu righe."""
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
                # |- mantiene le righe di JavaScript e JSON come testo, non come chiavi YAML.
                lines.append(pad + key + ": |-\n" + "\n".join(" " * (indent + 2) + line for line in item.rstrip().split("\n")))
            else:
                lines.append(pad + key + ": " + json.dumps(item, ensure_ascii=False))
        return "\n".join(lines)
    return "\n".join(pad + "-\n" + yaml(item, indent + 2) if isinstance(item, (dict, list))
                     else pad + "- " + json.dumps(item) for item in value)


def add(group, name, method, path, status=200, body=None, checks="", before="", stub=False):
    """Registra un caso senza eseguirlo.

    group/name identificano cartella e richiesta; method/path/body descrivono
    la chiamata. status e checks sono le attese. before prepara le variabili
    prima dell'invio. stub=True indirizza la richiesta allo stub di controllo,
    altrimenti il destinatario e il microservizio reale sotto prova.
    """
    CASES.setdefault(group, []).append(dict(name=name, method=method, path=path, status=status,
                                          body=body, checks=checks, before=before, stub=stub))


def start(group):
    """Prepara un ID nuovo per la suite e controlla il percorso health del servizio."""
    # L'ID cambia a ogni esecuzione, quindi i dati del precedente tentativo non interferiscono.
    add(group, "Servizio pronto", "GET", "/health", checks='expect(res.body.status).to.equal("ok");',
        before='bru.setVar("playerId", "component-" + Date.now() + "-" + Math.random().toString(16).slice(2, 9));')
    # health ammette GET: qui POST deve essere rifiutato con 405, non accettato con 200.
    add(group, "Metodo health non supportato", "POST", "/health", 405)


def config(group, name, **settings):
    """Aggiunge un comando che cambia soltanto lo scenario o il guasto dello stub."""
    add(group, name, "POST", "/__configure", body=settings, stub=True,
        checks='expect(res.body.configured).to.equal(true);')


def reset(group, name="Azzera chiamate e stato dello stub", fresh=False):
    """Azzera lo stub; fresh=True cambia anche giocatore per iniziare uno scenario indipendente."""
    add(group, name, "POST", "/__reset", stub=True, checks='expect(res.body.calls).to.equal(0);',
        before='bru.setVar("playerId", "component-" + Date.now() + "-" + Math.random().toString(16).slice(2, 9));' if fresh else "")


def error(group, name, method, path, code, status=400, body=None):
    """Un errore previsto e un test superato: controlliamo sia HTTP sia il codice JSON dell'errore."""
    add(group, name, method, path, status, body, f'expect(res.body.error).to.equal({json.dumps(code)});')


def catalog_cases():
    """Verifica l'unica API del catalogo condivisa da utenti e servizi autorizzati."""
    g = "catalog"
    start(g)
    add(g, "Catalogo pubblico", "GET", "/monsters", checks='''expect(res.body.count).to.equal(40);
expect(res.body.items).to.have.length(40);
expect(res.body.items.filter(m => m.rarity === "comune")).to.have.length(22);
expect(res.body.items.filter(m => m.rarity === "raro")).to.have.length(12);
expect(res.body.items.filter(m => m.rarity === "epico")).to.have.length(6);
// I metadati sono di presentazione; i 40 ID e la distribuzione restano quelli del gioco.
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
    # Verifichiamo il formato binario con gli header: un JPEG non va letto come JSON o SVG.
    jpeg_checks = 'expect(res.headers["content-type"]).to.include("image/jpeg"); expect(Number(res.headers["content-length"])).to.be.greaterThan(1000);'
    for monster_id, rarity in (("braciacoda", "comune"), ("leviatano-cremisi", "epico"), ("frostalto", "raro")):
        add(g, f"Immagine JPEG {rarity} pubblico", "GET", f"/monsters/{monster_id}/image", checks=jpeg_checks)
    error(g, "Immagine assente pubblico", "GET", "/monsters/non-esiste/image", "monster_not_found", 404)


def players_cases():
    """Verifica profili, XP cumulativi e soglie attraversate nel database dedicato di prova."""
    g, p = "players", "/internal/players/{{playerId}}"
    start(g)
    add(g, "Crea profilo di prova", "POST", "/internal/players", body={"player_id": "{{playerId}}", "display_name": "Component Player"}, checks='expect(res.body.player_id).to.equal(bru.getVar("playerId"));')
    error(g, "Nome vuoto", "POST", "/internal/players", "invalid_name", body={"player_id": "bad-name", "display_name": ""})
    add(g, "Profilo iniziale", "GET", "/players/{{playerId}}", checks='expect(res.body.xp).to.equal(0); expect(res.body.next_reward_at).to.equal(150);')
    error(g, "Profilo assente", "GET", "/players/nonexistent-component-player", "player_not_found", 404)
    error(g, "ID giocatore non valido", "GET", "/players/bad!id", "invalid_player_id")
    # Ogni tupla contiene: ID incontro, esito e totale atteso dopo il calcolo XP di Giocatori.
    # Gli ID restano uguali nei tentativi ripetuti per controllare il riconoscimento dei duplicati.
    events = [("win-1", "win", 50, 50), ("draw-1", "draw", 25, 75), ("loss-1", "loss", 0, 75),
              ("win-2", "win", 50, 125), ("win-3", "win", 50, 175)]
    for identifier, outcome, earned, total in events:
        checks = f'expect(res.body.xp_earned).to.equal({earned}); expect(res.body.xp_after).to.equal({total});'
        if total == 175:
            # Da 125 a 175 viene attraversata la soglia 150, anche senza fermarsi esattamente a 150.
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([150]);'
        else:
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([]);'
        add(g, f"{identifier} totale {total} XP", "POST", p + "/xp", body={"encounter_id": identifier, "outcome": outcome}, checks=checks)
    add(g, "Ripetizione XP senza duplicati", "POST", p + "/xp", body={"encounter_id": "win-3", "outcome": "win"}, checks='expect(res.body.xp_after).to.equal(175); expect(res.body.reward_thresholds).to.deep.equal([150]);')
    error(g, "Stesso incontro con esito diverso", "POST", p + "/xp", "event_conflict", 409, {"encounter_id": "win-3", "outcome": "draw"})
    error(g, "Esito non valido", "POST", p + "/xp", "invalid_outcome", body={"encounter_id": "bad", "outcome": "unknown"})
    error(g, "Il chiamante non puo imporre gli XP", "POST", p + "/xp", "invalid_request", body={"encounter_id": "bad", "outcome": "win", "xp_earned": 999})
    error(g, "Accredito senza giocatore", "POST", "/internal/players/nonexistent-component-player/xp", "player_not_found", 404, {"encounter_id": "bad", "outcome": "win"})
    # La seconda soglia viene raggiunta con un pareggio: il diritto dipende dagli XP totali.
    for identifier, outcome, earned, total in [("win-4", "win", 50, 225), ("win-5", "win", 50, 275), ("draw-2", "draw", 25, 300)]:
        checks = f'expect(res.body.xp_after).to.equal({total});'
        if total == 300:
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([300]);'
        else:
            checks += ' expect(res.body.reward_thresholds).to.deep.equal([]);'
        add(g, "Avanzamento a " + str(total), "POST", p + "/xp", body={"encounter_id": identifier, "outcome": outcome}, checks=checks)
    add(g, "Totale cumulativo conservato", "GET", "/players/{{playerId}}", checks='expect(res.body.xp).to.equal(300); expect(res.body.next_reward_at).to.equal(450);')
    # Un vecchio evento restituisce il suo totale e le sue soglie originali,
    # anche se nel frattempo altri incontri hanno fatto avanzare il giocatore.
    add(g, "Ripeti evento passato dopo altri accrediti", "POST", p + "/xp", body={"encounter_id": "win-3", "outcome": "win"}, checks='expect(res.body.xp_after).to.equal(175); expect(res.body.reward_thresholds).to.deep.equal([150]);')
    add(g, "Il vecchio evento non modifica il profilo", "GET", "/players/{{playerId}}", checks='expect(res.body.xp).to.equal(300); expect(res.body.next_reward_at).to.equal(450); expect(res.body).not.to.have.property("pending_rewards");')


def collection_cases():
    """Prova Collezione con il suo MySQL reale e un Catalogo fittizio controllabile."""
    # p e il percorso della collezione; upgrade e reward sono le API interne degli effetti.
    g, p = "collection", "/players/{{playerId}}/collection"
    upgrade = "/internal/players/{{playerId}}/monsters/{{ownedId}}/upgrade"
    reward = "/internal/players/{{playerId}}/rewards"
    start(g)
    reset(g)
    # Lo stub offre esattamente tre comuni a 100: l'ordine puo variare, l'insieme deve essere quello.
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
    # 100 + 10 = 110. Ripetere lo stesso operation_id deve lasciare 110, non arrivare a 120.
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
    # Ogni guasto viene attivato, osservato e poi disattivato. La nuova inizializzazione
    # deve ancora essere possibile: un tentativo fallito non deve aver lasciato dati parziali.
    for mode in ("error", "invalid_json", "timeout"):
        config(g, "Catalogo controllato " + mode, fault={"target": "catalog", "mode": mode})
        error(g, "Dipendenza " + mode, "POST", "/players/{{playerId}}-" + mode + "/collection/initialize", "catalog_unavailable", 502)
        config(g, "Ripristina catalogo " + mode, fault=None)
        add(g, "Riprova inizializzazione " + mode, "POST", "/players/{{playerId}}-" + mode + "/collection/initialize", 201, checks='expect(res.body.initialized).to.equal(true); expect(res.body.items).to.have.length(3);')


def encounters_cases():
    """Prova Incontri e il suo MySQL, sostituendo le tre dipendenze HTTP con lo stub."""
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
    # Due mostri a 100 contro due a 50: 200 contro 100, +50 XP, +10 per ogni proprio comune.
    add(g, "Vittoria 2v2 punteggio e XP", "POST", p + "/encounters", 201, {"request_id": "win"}, '''expect(res.body.status).to.equal("completed"); expect(res.body.outcome).to.equal("win");
expect(res.body.player_score).to.equal(200); expect(res.body.opponent_score).to.equal(100); expect(res.body.xp_earned).to.equal(50);
expect(res.body.upgrades.map(u=>u.amount)).to.deep.equal([10,10]);
expect(res.body.opponent_team).to.have.length(2); expect(new Set(res.body.opponent_team.map(m=>m.id)).size).to.equal(2);
expect(res.body.opponent_team.every(m=>!['common-a','common-b'].includes(m.id))).to.equal(true);
bru.setVar("encounterId",res.body.encounter_id); bru.setVar("encounterSnapshot",JSON.stringify(res.body));''')
    # Il registro dello stub verifica la collaborazione: non basta che Incontri dichiari successo.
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
    # I primi due mostri valgono ora 110, il terzo 100: 320 contro 150; differenza 170, 10% = 17.
    add(g, "Vittoria 3v3 con statistiche aggiornate", "POST", p + "/encounters", 201, {"request_id": "three"}, 'expect(res.body.player_score).to.equal(320); expect(res.body.opponent_score).to.equal(150); expect(res.body.upgrades.map(u=>u.amount)).to.deep.equal([17,17,17]);')
    for mode, code, status in [("error", "stub_failure", 502), ("invalid_json", "upstream_unavailable", 502), ("timeout", "upstream_timeout", 504)]:
        config(g, "Catalogo controllato " + mode, fault={"target": "catalog", "mode": mode})
        error(g, "Catalogo " + mode, "POST", p + "/encounters", code, status, {"request_id": "bad-" + mode})
        config(g, "Ripristina dopo " + mode, fault=None)
    # Il mostro viene consegnato, ma lo stub ritarda la risposta oltre il timeout.
    # Il recupero deve confermare lo stesso premio, non estrarne uno nuovo o applicare due incrementi.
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
    # Un altro scenario indipendente: 125 + 25 = 150 XP, ma non esistono mostri da aggiungere.
    reset(g, "Nuovo giocatore con catalogo completo", fresh=True)
    config(g, "Tutti i mostri gia posseduti", catalog_owned=True, initial_xp=125)
    add(g, "Squadra a catalogo completo", "PUT", p + "/team", body={"monster_ids": ["common-a"]})
    add(g, "Premio esaurito dopo pareggio", "POST", p + "/encounters", 201, {"request_id": "full-catalog"}, 'expect(res.body.outcome).to.equal("draw"); expect(res.body.xp_after).to.equal(150); expect(res.body.rewards[0].status).to.equal("exhausted"); expect(res.body.rewards[0].monster).to.equal(null);')
    add(g, "Nessuna consegna a catalogo completo", "GET", "/__calls", stub=True, checks='expect(res.body.filter(c=>c.path.endsWith("/rewards"))).to.have.length(0);')


def explain_case(case):
    """Descrive scopo e attesa del caso senza cambiare richiesta o asserzioni."""
    status_notes = {
        200: "Attesa HTTP 200: la richiesta viene gestita correttamente.",
        201: "Attesa HTTP 201: il servizio restituisce la creazione o la ricevuta della stessa operazione.",
        202: "Attesa HTTP 202: il risultato e salvato, ma gli effetti vanno ancora completati.",
        400: "Attesa HTTP 400: il servizio deve rifiutare dati che violano il contratto o le regole.",
        404: "Attesa HTTP 404: la risorsa richiesta non esiste per il giocatore o nel catalogo.",
        405: "Attesa HTTP 405: health consente GET, quindi il POST di questo caso deve essere rifiutato.",
        409: "Attesa HTTP 409: la richiesta entra in conflitto con un'operazione o uno stato gia registrato.",
        502: "Attesa HTTP 502: una dipendenza fallisce o restituisce una risposta che il servizio non puo usare.",
        504: "Attesa HTTP 504: la dipendenza non risponde entro il timeout del servizio.",
    }
    details = {
        "Vittoria 2v2 punteggio e XP": "Fixture: due propri mostri a 100 contro due avversari a 50. Totali 200 e 100, 50 XP e incrementi 10/10.",
        "Vittoria 3v3 con statistiche aggiornate": "I propri mostri valgono 110, 110 e 100: totale 320 contro 150. Il 10% di 170 vale 17 per ciascun comune.",
        "Pareggio 1v1": "Il mostro common-c e l'avversario valgono entrambi 100: pareggio, 25 XP e nessun incremento.",
        "Sconfitta 1v1": "Il proprio mostro vale 100 contro 150: sconfitta, zero XP e nessun incremento.",
        "Risposta persa dopo consegna": "Lo stub aggiunge il premio ma la risposta va in timeout. US-14 conserva la scelta e ritenta la consegna con lo stesso operation_id.",
        "Riprendi stesso risultato": "Usiamo l'ID dell'incontro pendente. Esito e premio devono restare gli stessi mentre si completano gli effetti mancanti.",
        "Nessun effetto duplicato nello stub": "Attese: 150 XP, un solo accredito, un incremento e una consegna; nessuna conferma a Giocatori, quattro mostri posseduti e forza 105 per common-a.",
        "Premio esaurito dopo pareggio": "125 + 25 raggiunge 150 XP. Il catalogo e gia tutto posseduto: si chiude il diritto senza aggiungere mostri.",
        "Nessuna consegna a catalogo completo": "Nel registro non deve esserci POST /rewards: US-14 registra localmente il catalogo esaurito.",
        "Ripetizione non chiama dipendenze": "Il risultato completato e gia nel database di Incontri: il numero di chiamate allo stub deve restare invariato.",
        "Controlla chiamate XP e potenziamenti": "Interroghiamo il registro dello stub: il successo richiede anche invii corretti, non soltanto una risposta positiva al client.",
        "Storico e snapshot originali": "Lo storico deve conservare le statistiche usate per combattere, anche dopo il potenziamento dei mostri posseduti.",
        "Tre comuni iniziali": "Lo stub offre esattamente tre comuni distinti, tutti a 100. Salviamo un ID e la collezione iniziale per i casi successivi.",
        "Una sola richiesta al catalogo": "La prima inizializzazione consulta lo stub, la seconda riconosce i dati gia creati e non lo richiama.",
        "Incremento di dieci": "Tutte le statistiche partono da 100: dopo +10 devono essere 110. Conserviamo la risposta per confrontarla con il tentativo ripetuto.",
        "Incremento ripetuto senza raddoppio": "Stesso operation_id e stessi dati devono restituire la ricevuta precedente: i valori restano 110, non 120.",
        "Applica massimali del comune": "Un incremento molto grande deve fermarsi ai limiti: forza 200, salute 300, velocita 150, resistenza 500.",
        "win-3 totale 175 XP": "Da 125 a 175 viene attraversata la soglia 150: Giocatori restituisce [150] anche se 175 non e un multiplo di 150.",
        "Ripetizione XP senza duplicati": "Rimandiamo lo stesso incontro: totale 175 e la stessa soglia [150], senza un nuovo accredito.",
        "Avanzamento a 300": "Il pareggio porta da 275 a 300: Giocatori restituisce la nuova soglia [300].",
        "Totale cumulativo conservato": "Dopo gli accrediti gli XP restano 300 e la prossima soglia e 450; Giocatori non traccia lo stato di consegna dei premi.",
    }
    notes = ["Scopo: " + case["name"] + ".", status_notes[case["status"]]]
    if case["stub"]:
        notes.append("Destinatario: stub di prova. Questa richiesta prepara lo scenario o osserva le chiamate e gli effetti simulati.")
    else:
        notes.append("Destinatario: microservizio reale sotto prova, raggiunto direttamente senza Gateway.")
    if case["name"] in details:
        notes.append(details[case["name"]])
    if case["path"] == "/__reset":
        notes.append("Si azzera soltanto la memoria dello stub; il database del componente rimane separato e non viene cancellato.")
    if case["path"] == "/__configure":
        notes.append("Il body sceglie risposte o guasti controllati; le richieste successive devono osservare questo scenario.")
    if case["name"].startswith("Riprova inizializzazione"):
        notes.append("Dopo il ripristino il servizio deve poter inizializzare davvero: il tentativo fallito non deve aver lasciato una collezione parziale.")
    if case["before"]:
        notes.append("Preparazione: viene generato un playerId nuovo in memoria, riutilizzato dalle richieste successive della sequenza.")
    if "bru.getVar" in case["checks"] or "{{playerId}}" in case["path"]:
        notes.append("Eseguire i casi nell'ordine numerico: identificativi e snapshot arrivano dalle richieste precedenti della stessa cartella.")
    return "\n".join(notes)


def comment_script(code, preparation=False):
    """Aggiunge solo commenti JavaScript; ogni istruzione originale resta identica."""
    lines = ["// Preparazione delle variabili prima dell'invio della richiesta." if preparation
             else "// Controlli sulla risposta: expect confronta i dati ricevuti con le attese del caso."]
    for line in code.splitlines():
        if "bru.setVar(" in line:
            lines.append("// Conserviamo valori in memoria per le richieste successive, senza modificare gli ambienti sul disco.")
        if "JSON.stringify(" in line:
            lines.append("// Serializziamo una copia del risultato: le risposte future saranno confrontate con questo snapshot.")
        if "JSON.parse(" in line:
            lines.append("// Ricostruiamo lo snapshot salvato; deep.equal confronta i dati interni, non l'identita dell'oggetto.")
        elif ".deep.equal(" in line:
            lines.append("// Confronto completo del contenuto di liste o oggetti, compresi valori e ordine degli elementi.")
        if ".filter(" in line:
            lines.append("// filter seleziona soltanto i mostri o le chiamate che soddisfano la condizione indicata.")
        if ".find(" in line:
            lines.append("// find recupera l'elemento specifico da controllare nel risultato o nel registro dello stub.")
        if "new Set(" in line:
            lines.append("// Set elimina i duplicati: la sua dimensione permette di verificare che gli ID siano distinti.")
        if ".every(" in line:
            lines.append("// every deve risultare true: la condizione deve valere per tutti gli elementi della lista.")
        if ".map(" in line:
            lines.append("// map estrae i campi utili dalla lista per confrontarli con i valori attesi.")
        if ".to.have.length(" in line:
            lines.append("// Controlliamo anche quante risorse o chiamate sono presenti, non soltanto un singolo valore.")
        lines.append(line)
    return "\n".join(lines)


def request_yaml(document, explanation):
    """Inserisce spiegazioni come commenti YAML, senza aggiungere campi eseguiti da Bruno."""
    import textwrap
    lines = []
    for paragraph in explanation.splitlines():
        lines.extend("# " + line for line in textwrap.wrap(paragraph, width=100))
    sections = {
        "info:": "Nome e posizione nella sequenza: seq stabilisce l'ordine delle richieste.",
        "http:": "Chiamata da inviare: le variabili {{...}} vengono sostituite con i valori dell'ambiente o della sequenza.",
        "runtime:": "Asserzioni e script eseguiti da Bruno. Un HTTP di errore e corretto quando coincide con l'attesa.",
        "settings:": "Codifica correttamente l'URL prima dell'invio.",
    }
    for line in yaml(document).splitlines():
        if line in sections:
            lines.extend(["", "# " + sections[line]])
        lines.append(line)
    return "\n".join(lines) + "\n"


def generate():
    """Produce file leggibili per Bruno GUI/CLI e descrizioni equivalenti per Postman."""
    # mkdir(exist_ok=True) consente di aggiornare una collezione gia generata.
    COLLECTION.mkdir(parents=True, exist_ok=True)
    (COLLECTION / "opencollection.yml").write_text("# Metadati della collezione: le richieste sono nei file YAML delle singole cartelle.\n" + yaml({"opencollection": "1.0.0", "info": {"name": "Monster Tamers - test API", "version": "1"}, "bundled": False}) + "\n", encoding="utf-8")
    environments = COLLECTION / "environments"
    environments.mkdir(exist_ok=True)
    postman_folders = []
    ports = {"catalog": (5101, None), "collection": (5102, 5202), "players": (5103, None), "encounters": (5104, 5204)}
    for group, cases in CASES.items():
        folder = COLLECTION / group
        folder.mkdir(exist_ok=True)
        # Queste cartelle contengono i file prodotti dalle definizioni qui sopra.
        # Quando un caso viene rinominato o rimosso, eliminiamo il vecchio YAML:
        # lasciarlo attivo farebbe eseguire a Bruno una richiesta ormai superata.
        expected_names = {f"{index:02d} {case['name']}.yml" for index, case in enumerate(cases, 1)}
        for previous in folder.glob("*.yml"):
            if previous.name not in expected_names:
                previous.unlink()
        port, stubport = ports[group]
        # La GUI gira sull'host e usa localhost. Il runner gira nella rete Compose
        # e raggiunge i container tramite i nomi service e dependencies.
        for suffix in ("component", "docker"):
            variables = [{"name": "baseUrl", "value": f"https://localhost:{port}" if suffix == "component" else "https://service:5000"}]
            if stubport:
                variables.append({"name": "stubUrl", "value": f"https://localhost:{stubport}" if suffix == "component" else "https://dependencies:5000"})
            # La GUI riceve il token offline; il runner lo legge dal secret.
            variables.append({"name": "accessToken", "value": ""})
            environment_note = "# Ambiente per Bruno GUI sul computer: usa le porte pubblicate soltanto dal progetto di prova.\n" if suffix == "component" else "# Ambiente del runner Docker: usa i nomi dei container nella rete isolata del componente.\n"
            (environments / f"{group}-{suffix}.yml").write_text(environment_note + "# baseUrl indica il servizio reale; stubUrl, se presente, indica il suo sostituto HTTP controllabile.\n" + yaml({"name": group + "-" + suffix, "variables": variables}) + "\n", encoding="utf-8")
        exported = []
        for index, case in enumerate(cases, 1):
            # La stessa descrizione compare nei commenti YAML e nell'export Postman.
            explanation = explain_case(case)
            url = ("{{stubUrl}}" if case["stub"] else "{{baseUrl}}") + case["path"]
            http = {"method": case["method"], "url": url, "auth": "inherit"}
            if case["body"] is not None:
                http["body"] = {"type": "json", "data": json.dumps(case["body"], indent=2)}
            # Ogni caso verifica lo stato HTTP. Gli script aggiungono i confronti sui dati.
            runtime = {"assertions": [{"expression": "res.status", "operator": "eq", "value": str(case["status"])}]}
            scripts = []
            if case["before"]:
                scripts.append({"type": "before-request", "code": comment_script(case["before"], preparation=True)})
            if case["checks"]:
                scripts.append({"type": "tests", "code": "test(" + json.dumps(case["name"]) + ", function () {\n" + comment_script(case["checks"]) + "\n});"})
            if scripts:
                runtime["scripts"] = scripts
            document = {"info": {"name": case["name"], "type": "http", "seq": index}, "http": http, "runtime": runtime, "settings": {"encodeUrl": True}}
            # Il prefisso numerico rende visibile l'ordine anche nell'elenco dei file.
            (folder / f"{index:02d} {case['name']}.yml").write_text(request_yaml(document, explanation), encoding="utf-8")
            def convert(code):
                """Traduce solo le API del client: i confronti e i valori attesi restano uguali."""
                return code.replace('res.headers["content-type"]', 'pm.response.headers.get("Content-Type")').replace('res.headers["content-length"]', 'pm.response.headers.get("Content-Length")').replace("bru.setVar(", "pm.collectionVariables.set(").replace("bru.getVar(", "pm.collectionVariables.get(").replace("res.body", "pm.response.json()").replace("expect(", "pm.expect(")
            # JSON non ammette commenti liberi: usiamo description e commenti negli script.
            req = {"method": case["method"], "url": url, "description": explanation, "header": [{"key": "Content-Type", "value": "application/json"}]}
            if case["body"] is not None:
                req["body"] = {"mode": "raw", "raw": json.dumps(case["body"])}
            tests = '// Lo stato atteso appartiene a questo caso: anche 400 o 202 possono indicare un test superato.\n' + f'pm.test("HTTP {case["status"]}", function() {{ pm.response.to.have.status({case["status"]}); }});'
            if case["checks"]:
                # Gli header del JPEG si leggono senza provare a decodificare il corpo come JSON.
                checks = convert(comment_script(case["checks"])).replace("String(pm.response.json())", "pm.response.text()")
                tests += '\npm.test(' + json.dumps(case["name"]) + ', function(){\n' + checks + '\n});'
            events = [{"listen": "test", "script": {"type": "text/javascript", "exec": tests.splitlines()}}]
            if case["before"]:
                events.insert(0, {"listen": "prerequest", "script": {"type": "text/javascript", "exec": convert(comment_script(case["before"], preparation=True)).splitlines()}})
            exported.append({"name": f"{index:02d} {case['name']}", "request": req, "event": events})
        # Nell'export ogni cartella imposta le porte del proprio componente prima dell'invio.
        set_urls = f'pm.variables.set("baseUrl", "https://localhost:{port}");' + (f' pm.variables.set("stubUrl", "https://localhost:{stubport}");' if stubport else "")
        postman_folders.append({"name": group, "event": [{"listen": "prerequest", "script": {"type": "text/javascript", "exec": [set_urls]}}], "item": exported})
    destination = ROOT / "docs" / "tests"
    destination.mkdir(parents=True, exist_ok=True)
    export = {"info": {"name": "Monster Tamers - test di componente", "description": "Test dei singoli servizi con database dedicati e dipendenze HTTP sostituite da stub dove necessarie. Le descrizioni delle richieste spiegano preparazione e risultati attesi.", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"}, "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}]}, "variable": [{"key": "accessToken", "value": ""}], "item": postman_folders}
    (destination / "component.postman_collection.json").write_text(json.dumps(export, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({group: len(cases) for group, cases in CASES.items()}))


if __name__ == "__main__":
    # Prima registriamo i casi, poi scriviamo i file: nessun test viene eseguito qui.
    catalog_cases()
    players_cases()
    collection_cases()
    encounters_cases()
    generate()
