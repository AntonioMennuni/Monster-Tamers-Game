# Generate integration tests readable by both Bruno GUI and CLI.
# Verification requests pass through the Gateway and use real services and
# databases. Initial setup and service stops/restarts happen externally; HTTP
# tests contain no Docker commands or SQL access. The four groups match the
# phases documented in COMANDI_INTEGRATION_TESTS.md.
import json
from pathlib import Path

import generate_bruno as component

ROOT = Path(__file__).resolve().parents[2]
COLLECTION = Path(__file__).parent / "bruno"
GROUPS = {}


def add(group, name, method, path, status=200, body=None, checks="", note="", before="", url=None):
    # Register a request, expectations, and explanation; do not send HTTP traffic yet.
    GROUPS.setdefault(group, []).append(dict(name=name, method=method,
        url=url or "{{gatewayUrl}}" + path, status=status, body=body,
        checks=checks, before=before, note=note))


def profile(group, player, expected):
    # Check XP in Players, then save them for the next encounter.
    add(group, f"Profilo {player} a {expected} XP", "GET", f"/api/v1/players/{player}", checks=f'''
// Read the total from Players through the Gateway, after Encounters effects are applied.
expect(res.body.player_id).to.equal("{player}");
expect(res.body.xp).to.equal({expected});
expect(res.body.next_reward_at).to.equal({(expected // 150 + 1) * 150});
expect(res.body).not.to.have.property("pending_rewards");
bru.setVar("xpBefore", res.body.xp);
''', note="Verify that the total persists in Players and XP is not consumed by rewards.")


def read_owned(group, player, prepare_team=False):
    # Save a collection snapshot to detect changes and duplicates.
    checks = '''
// This copy represents the owned monsters before the next action.
expect(res.body.count).to.equal(res.body.items.length);
expect(new Set(res.body.items.map(m => m.id)).size).to.equal(res.body.count);
bru.setVar("ownedBefore", JSON.stringify(res.body.items));
'''
    if prepare_team:
        checks += '''
// The fixture upgraded epic monsters in ID order; use the same order here.
const epics = res.body.items.filter(m => m.rarity === "epico").sort((a,b) => a.id.localeCompare(b.id));
expect(epics.length).to.be.at.least(1);
bru.setVar("epicA", epics[0].id);
if (epics.length >= 3) { bru.setVar("epicB", epics[1].id); bru.setVar("epicC", epics[2].id); }
'''
    add(group, f"Fotografa collezione {player}", "GET", f"/api/v1/players/{player}/collection",
        checks=checks, note="Test snapshot: data is read from the real Collection service.")


def team(group, player, ids, label):
    # Save a real team; the test requires Encounters to recognize owned monsters.
    add(group, label, "PUT", f"/api/v1/players/{player}/team", body={"monster_ids": ids}, checks='''
expect(res.body.valid).to.equal(true);
expect(res.body.monster_ids).to.deep.equal(res.body.items.map(m => m.id));
bru.setVar("teamIds", JSON.stringify(res.body.monster_ids));
''', note="Encounters verifies the Players profile and monster ownership through Collection.")


# The oracle uses the requirements formula, does not import rules.py, and does not
# assume a specific random draw. It recalculates the result from the received snapshots.
ENCOUNTER_CHECKS = '''
const result = res.body;
const catalog = JSON.parse(bru.getVar("catalogSnapshot"));
const owned = JSON.parse(bru.getVar("ownedBefore"));
const weights = {forza:7, salute:6, velocita:3, resistenza:5};
const score = m => Math.floor(Object.entries(weights).reduce((sum,[key,w]) => sum + m.stats[key]*w, 0) / 21 + 0.5);
const ids = result.player_team.map(m => m.id);
expect(ids).to.deep.equal(JSON.parse(bru.getVar("teamIds")));
expect(result.opponent_team).to.have.length(ids.length);
expect(new Set(result.opponent_team.map(m => m.id)).size).to.equal(ids.length);
// Each opponent must come from the real catalog and differ from the selected monsters.
for (const enemy of result.opponent_team) {
  const original = catalog.find(m => m.id === enemy.id);
  expect(original).not.to.equal(undefined);
  expect(ids.includes(enemy.id)).to.equal(false);
  expect(enemy.stats).to.deep.equal(original.stats);
  expect(enemy.score).to.equal(score(enemy));
}
for (const member of result.player_team) {
  expect(member.stats).to.deep.equal(owned.find(m => m.id === member.id).stats);
  expect(member.score).to.equal(score(member));
}
const playerScore = result.player_team.reduce((sum,m) => sum + score(m), 0);
const opponentScore = result.opponent_team.reduce((sum,m) => sum + score(m), 0);
expect(result.player_score).to.equal(playerScore);
expect(result.opponent_score).to.equal(opponentScore);
const difference = playerScore - opponentScore;
const outcome = difference > 0 ? "win" : difference === 0 ? "draw" : "loss";
expect(result.outcome).to.equal(outcome);
const percent = {comune:10, raro:5, epico:2};
const upgrades = difference > 0 ? result.player_team.map(m => ({monster_id:m.id, amount:Math.floor(difference*percent[m.rarity]/100 + 0.5)})) : [];
expect(result.upgrades).to.deep.equal(upgrades);
'''

COMPLETED_CHECKS = '''
expect(result.status).to.equal("completed");
expect(result.xp_earned).to.equal({win:50, draw:25, loss:0}[result.outcome]);
const beforeXP = Number(bru.getVar("xpBefore"));
expect(result.xp_after).to.equal(beforeXP + result.xp_earned);
// Check threshold crossing, including when the total exceeds 150.
const thresholds = [];
for (let step = Math.floor(beforeXP/150)+1; step <= Math.floor(result.xp_after/150); step++) thresholds.push(step*150);
expect(result.rewards.map(r => r.threshold_xp)).to.deep.equal(thresholds);
for (const reward of result.rewards) {
  if (owned.length === catalog.length) {
    expect(reward.status).to.equal("exhausted"); expect(reward.monster).to.equal(null);
  } else {
    expect(reward.status).to.equal("assigned");
    expect(owned.some(m => m.id === reward.monster.id)).to.equal(false);
    expect(reward.monster.stats).to.deep.equal(catalog.find(m => m.id === reward.monster.id).stats);
  }
}
bru.setVar("encounterSnapshot", JSON.stringify(result));
bru.setVar("encounterId", result.encounter_id);
'''

COLLECTION_CHECKS = '''
const encounter = JSON.parse(bru.getVar("encounterSnapshot"));
const before = JSON.parse(bru.getVar("ownedBefore"));
const assigned = encounter.rewards.filter(r => r.status === "assigned");
expect(res.body.count).to.equal(before.length + assigned.length);
expect(new Set(res.body.items.map(m => m.id)).size).to.equal(res.body.count);
const caps = {
  comune:{forza:200,salute:300,velocita:150,resistenza:500},
  raro:{forza:400,salute:500,velocita:320,resistenza:750},
  epico:{forza:600,salute:750,velocita:500,resistenza:1000}
};
// Start from snapshots taken BEFORE the encounter; even after recovery, each upgrade must appear only once.
for (const previous of before) {
  const actual = res.body.items.find(m => m.id === previous.id);
  const upgrade = encounter.upgrades.find(u => u.monster_id === previous.id);
  const original = encounter.player_team.find(m => m.id === previous.id) || previous;
  const expected = {...original.stats};
  if (upgrade) for (const key of Object.keys(expected)) expected[key] = Math.min(caps[previous.rarity][key], expected[key]+upgrade.amount);
  expect(actual.stats).to.deep.equal(expected);
}
for (const reward of assigned) {
  expect(res.body.items.find(m => m.id === reward.monster.id).stats).to.deep.equal(reward.monster.stats);
}
bru.setVar("collectionAfter", JSON.stringify(res.body.items));
'''


def collection_after(group, player):
    # Read effects from Collection instead of relying only on the Encounters response.
    add(group, f"Controlla effetti in Collezione {player}", "GET", f"/api/v1/players/{player}/collection",
        checks=COLLECTION_CHECKS, note="Verify upgrades, stat caps, new rewards, and absence of duplicates in the Collection database.")


def replay(group, player, request_id):
    # Retry a completed request and read the persisted effects again.
    add(group, f"Ripeti {request_id}", "POST", f"/api/v1/players/{player}/encounters", body={"request_id": request_id},
        checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));',
        note="The same request_id must return the same encounter, opponents, and reward with HTTP 200.")
    add(group, f"Collezione invariata dopo {request_id}", "GET", f"/api/v1/players/{player}/collection",
        checks='expect(res.body.items).to.deep.equal(JSON.parse(bru.getVar("collectionAfter")));',
        note="A replay must not apply upgrades again or deliver a second reward.")


def catalog_snapshot(group):
    # Each phase loads its own variables; separate runners do not share memory.
    add(group, "Snapshot del catalogo reale", "GET", "/api/v1/catalog/monsters", checks='''
expect(res.body.count).to.equal(40);
bru.setVar("catalogSnapshot", JSON.stringify(res.body.items));
''', note="The real catalog lets the test verify opponents, initial stats, and rewards.")


def normal_cases():
    # Test normal service interactions, propagated errors, and two reward thresholds.
    group = "01-flusso"
    add(group, "Gateway pronto", "GET", "/health", checks='expect(res.body.status).to.equal("ok");')
    # Reuse the method, body, status, and assertions from the public Catalog cases.
    # The Gateway prefix is /api/v1/catalog; only the URL base changes.
    # If the module has already registered component cases, reuse them:
    # importing both for inspection must not duplicate requests.
    if "catalog" not in component.CASES:
        component.catalog_cases()
    for case in component.CASES["catalog"]:
        if case["name"].endswith("pubblico"):
            add(group, case["name"], case["method"], case["path"], case["status"],
                case["body"], case["checks"], note="The component-test expectations are checked through the Gateway.",
                url="{{catalogUrl}}" + case["path"])
    catalog_snapshot(group)
    base = "/api/v1/players/integration-player"
    profile(group, "integration-player", 0)
    add(group, "Collezione iniziale preparata", "GET", base + "/collection", checks='''
expect(res.body.items).to.have.length(3);
expect(res.body.items.every(m => m.rarity === "comune")).to.equal(true);
expect(new Set(res.body.items.map(m => m.id)).size).to.equal(3);
const catalog = JSON.parse(bru.getVar("catalogSnapshot"));
for (const monster of res.body.items) expect(monster.stats).to.deep.equal(catalog.find(m => m.id === monster.id).stats);
bru.setVar("starterA", res.body.items[0].id); bru.setVar("starterB", res.body.items[1].id); bru.setVar("starterC", res.body.items[2].id);
bru.setVar("notOwned", catalog.find(m => !res.body.items.some(owned => owned.id === m.id)).id);
''', note="The prepare service creates the profile and starter collection through internal APIs before the suite begins.")
    add(group, "Modalita e XP pubblici", "GET", "/api/v1/encounter-options", checks='''
expect(res.body.items.map(m => m.team_size)).to.deep.equal([1,2,3]);
expect(res.body.xp).to.deep.equal({win:50,draw:25,loss:0});
''')
    add(group, "Salva bozza vuota", "PUT", base + "/team", body={"monster_ids": []}, checks='expect(res.body.valid).to.equal(false);')
    add(group, "Bozza vuota non combatte", "POST", base + "/encounters", 400, {"request_id": "empty"}, 'expect(res.body.error).to.equal("invalid_team");')
    for name, ids in (("Mostro non posseduto", ["{{notOwned}}"]), ("Duplicato nella squadra", ["{{starterA}}", "{{starterA}}"]),
                      ("Squadra oltre tre", ["{{starterA}}", "{{starterB}}", "{{starterC}}", "{{notOwned}}"])):
        add(group, name, "PUT", base + "/team", 400, {"monster_ids": ids}, 'expect(res.body.error).to.equal("invalid_team");',
            note="The error generated by Encounters must reach the client with the correct status and body.")
    add(group, "Errori non cambiano la bozza", "GET", base + "/team", checks='expect(res.body.monster_ids).to.deep.equal([]);')
    team(group, "integration-player", ["{{starterA}}", "{{starterB}}"], "Squadra base 2v2")
    add(group, "Client non decide l esito", "POST", base + "/encounters", 400,
        {"request_id": "forged", "outcome": "win"}, 'expect(res.body.error).to.equal("invalid_request");')
    read_owned(group, "integration-player")
    add(group, "Incontro base con avversari casuali", "POST", base + "/encounters", 201, {"request_id": "base-1"},
        ENCOUNTER_CHECKS + COMPLETED_CHECKS, note="The result may vary; verify the formula, teams, XP, and upgrades against the opponents actually selected.")
    add(group, "XP base coincidono con l incontro", "GET", base, checks='''
expect(res.body.xp).to.equal(JSON.parse(bru.getVar("encounterSnapshot")).xp_after);
''')
    collection_after(group, "integration-player")
    replay(group, "integration-player", "base-1")
    add(group, "Storico base contiene un solo incontro", "GET", base + "/encounters", checks='expect(res.body.count).to.equal(1); expect(res.body.items[0]).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));')

    # Setup guarantees wins with the original catalog, so exact totals and rewards
    # can be checked without overriding the server's randomness.
    read_owned(group, "integration-winner", prepare_team=True)
    profile(group, "integration-winner", 125)
    for index, size in enumerate((1, 2, 3, 1), 1):
        ids = ["{{epicA}}", "{{epicB}}", "{{epicC}}"][:size]
        team(group, "integration-winner", ids, f"Salva squadra vincente {index} da {size}")
        read_owned(group, "integration-winner")
        total = 125 + 50 * index
        extra = f'\nexpect(result.outcome).to.equal("win"); expect(result.xp_after).to.equal({total});\n'
        if index == 1:
            extra += 'bru.setVar("firstWinner", JSON.stringify(result));\n'
        add(group, f"Vittoria {index} in {size}v{size} totale {total}", "POST", "/api/v1/players/integration-winner/encounters", 201,
            {"request_id": f"winner-{index}"}, ENCOUNTER_CHECKS + COMPLETED_CHECKS + extra,
            note=f"Expect {total} XP; rewards are granted at 175 and 325 XP for thresholds 150 and 300.")
        collection_after(group, "integration-winner")
        if index in (1, 4):
            replay(group, "integration-winner", f"winner-{index}")
        profile(group, "integration-winner", total)
    add(group, "Resolve completato non ripete gli effetti", "POST", "/api/v1/players/integration-winner/encounters/{{encounterId}}/resolve", body={},
        checks='expect(res.body).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));')
    collection_after(group, "integration-winner")
    profile(group, "integration-winner", 325)
    add(group, "Storico conserva gli snapshot originali", "GET", "/api/v1/players/integration-winner/encounters", checks='''
expect(res.body.count).to.equal(4);
expect(new Set(res.body.items.map(m => m.encounter_id)).size).to.equal(4);
expect(res.body.items.find(m => m.request_id === "winner-1")).to.deep.equal(JSON.parse(bru.getVar("firstWinner")));
bru.setVar("historySnapshot", JSON.stringify(res.body.items));
''', note="The first encounter's stats remain historical after later upgrades.")
    add(group, "Paginazione attraversa il Gateway", "GET", "/api/v1/players/integration-winner/encounters?limit=2&offset=1",
        checks='expect(res.body.count).to.equal(4); expect(res.body.items).to.deep.equal(JSON.parse(bru.getVar("historySnapshot")).slice(1,3));')
    read_owned(group, "integration-full", prepare_team=True)
    profile(group, "integration-full", 125)
    team(group, "integration-full", ["{{epicA}}"], "Squadra con catalogo completo")
    add(group, "Soglia senza mostri disponibili", "POST", "/api/v1/players/integration-full/encounters", 201, {"request_id": "full-1"},
        ENCOUNTER_CHECKS + COMPLETED_CHECKS + '\nexpect(result.xp_after).to.equal(175); expect(result.rewards[0].status).to.equal("exhausted");',
        note="US-14 records exhausted, Players retains 175 XP, and Collection keeps 40 distinct monsters.")
    collection_after(group, "integration-full")
    replay(group, "integration-full", "full-1")
    profile(group, "integration-full", 175)
    # The final team is ready for the phase where Players is actually stopped.
    read_owned(group, "integration-recovery", prepare_team=True)
    team(group, "integration-recovery", ["{{epicA}}"], "Prepara squadra per recupero reale")


def fault_cases():
    # The orchestrator stops Players during the new encounter delay.
    group = "02-guasto"
    catalog_snapshot(group)
    read_owned(group, "integration-recovery", prepare_team=True)
    add(group, "Incontro pendente con Giocatori fermo", "POST", "/api/v1/players/integration-recovery/encounters", 202,
        {"request_id": "recovery-1"}, ENCOUNTER_CHECKS + '''
expect(result.status).to.equal("pending"); expect(result.outcome).to.equal("win");
expect(result).not.to.have.property("xp_earned");
expect(result.last_error.error).to.equal("upstream_unavailable");
expect(result.rewards).to.deep.equal([]);
bru.setVar("encounterSnapshot", JSON.stringify(result));
''', before='bru.setVar("teamIds", JSON.stringify([bru.getVar("epicA")]));',
        note="The orchestrator observes the profile read and stops Players before XP credit: US-14 saves the result and returns pending.")
    add(group, "Gateway propaga il servizio indisponibile", "GET", "/api/v1/players/integration-recovery", 502,
        checks='expect(res.body.error).to.equal("upstream_error");', note="Players is now actually stopped; the Gateway maps the connection error to 502.")
    collection_after(group, "integration-recovery")


def recovery_cases():
    # After restart, read the real pending state and complete the same outcome.
    group = "03-recupero"
    add(group, "Leggi incontro pendente", "GET", "/api/v1/players/integration-recovery/encounters/current", checks='''
expect(res.body.status).to.equal("pending"); expect(res.body.outcome).to.equal("win");
expect(res.body).not.to.have.property("xp_earned"); expect(res.body.last_error).to.be.an("object");
bru.setVar("pendingSnapshot", JSON.stringify(res.body)); bru.setVar("encounterId", res.body.encounter_id);
''', note="The result is already in the Encounters database; recovery must preserve its ID, teams, and outcome.")
    read_owned(group, "integration-recovery")
    add(group, "Nuova squadra bloccata durante pending", "PUT", "/api/v1/players/integration-recovery/team", 409,
        {"monster_ids": []}, 'expect(res.body.error).to.equal("encounter_pending");')
    add(group, "Nuovo incontro bloccato durante pending", "POST", "/api/v1/players/integration-recovery/encounters", 409,
        {"request_id": "blocked"}, 'expect(res.body.error).to.equal("encounter_pending");')
    add(group, "Completa incontro dopo riavvio", "POST", "/api/v1/players/integration-recovery/encounters/{{encounterId}}/resolve", body={}, checks='''
const pending = JSON.parse(bru.getVar("pendingSnapshot"));
expect(res.body.status).to.equal("completed"); expect(res.body.xp_after).to.equal(150);
for (const key of ["encounter_id","request_id","player_team","opponent_team","player_score","opponent_score","outcome","upgrades"]) expect(res.body[key]).to.deep.equal(pending[key]);
expect(res.body.rewards).to.have.length(1); expect(res.body.rewards[0].threshold_xp).to.equal(150);
expect(res.body.rewards[0].status).to.equal("assigned");
expect(res.body).not.to.have.property("last_error");
bru.setVar("encounterSnapshot", JSON.stringify(res.body));
''', note="Complete pending effects through real APIs; threshold 150 must produce one reward.")
    collection_after(group, "integration-recovery")
    replay(group, "integration-recovery", "recovery-1")
    profile(group, "integration-recovery", 150)
    add(group, "Recupero conserva un solo incontro", "GET", "/api/v1/players/integration-recovery/encounters", checks='expect(res.body.count).to.equal(1); expect(res.body.items[0]).to.deep.equal(JSON.parse(bru.getVar("encounterSnapshot")));')


def persistence_cases():
    # These reads happen after restarting the three stateful services.
    group = "04-persistenza"
    for player, xp, count, monsters in (("integration-winner", 325, 4, 8), ("integration-full", 175, 1, 40), ("integration-recovery", 150, 1, 5)):
        profile(group, player, xp)
        add(group, f"Storico persistente {player}", "GET", f"/api/v1/players/{player}/encounters", checks=f'''
expect(res.body.count).to.equal({count});
expect(res.body.items.every(item => item.status === "completed")).to.equal(true);
''', note="The application process has restarted; it must read this data back from its MySQL database.")
        add(group, f"Collezione persistente {player}", "GET", f"/api/v1/players/{player}/collection", checks=f'''
expect(res.body.count).to.equal({monsters});
expect(new Set(res.body.items.map(m => m.id)).size).to.equal({monsters});
''', note="Rewards remain available after Collection restarts.")


def generate():
    # Write YAML comments and the Postman export while preserving the same expectations.
    for suffix, gateway in (("integration", "https://localhost:5300"), ("integration-docker", "https://api-gateway:8000")):
        variables = [{"name": "gatewayUrl", "value": gateway}, {"name": "catalogUrl", "value": gateway + "/api/v1/catalog"}]
        variables.append({"name": "accessToken", "value": ""})
        (COLLECTION / "environments" / f"{suffix}.yml").write_text(
            "# All requests pass through the Gateway; this environment has no stubUrl.\n" +
            component.yaml({"name": suffix, "variables": variables}) + "\n", encoding="utf-8")
    folders = []
    for group, cases in GROUPS.items():
        directory = COLLECTION / "integration" / group
        directory.mkdir(parents=True, exist_ok=True)
        # Renames must also be reproducible; do not leave outdated cases active.
        expected_names = {f"{index:02d} {case['name']}.yml" for index, case in enumerate(cases, 1)}
        for previous in directory.glob("*.yml"):
            if previous.name not in expected_names:
                previous.unlink()
        exported = []
        for index, case in enumerate(cases, 1):
            description = (f"Scopo: {case['name']}.\nAttesa HTTP {case['status']}.\n"
                "Destinatario: Gateway reale, con servizi e database reali.\n" + case["note"] +
                "\nEseguire nell'ordine numerico della fase indicata nella guida.")
            http = {"method": case["method"], "url": case["url"], "auth": "inherit"}
            if case["body"] is not None:
                http["body"] = {"type": "json", "data": json.dumps(case["body"], indent=2)}
            runtime = {"assertions": [{"expression": "res.status", "operator": "eq", "value": str(case["status"])}]}
            scripts = []
            if case["before"]:
                scripts.append({"type": "before-request", "code": case["before"]})
            if case["checks"]:
                scripts.append({"type": "tests", "code": "test(" + json.dumps(case["name"]) + ", function () {\n" + case["checks"].strip() + "\n});"})
            if scripts:
                runtime["scripts"] = scripts
            document = {"info": {"name": case["name"], "type": "http", "seq": index}, "http": http, "runtime": runtime, "settings": {"encodeUrl": True}}
            (directory / f"{index:02d} {case['name']}.yml").write_text(component.request_yaml(document, description), encoding="utf-8")
            # Postman uses different APIs for variables and responses; assertions stay the same.
            def convert(code):
                return code.replace('res.headers["content-type"]', 'pm.response.headers.get("Content-Type")').replace('res.headers["content-length"]', 'pm.response.headers.get("Content-Length")').replace("bru.setVar(", "pm.collectionVariables.set(").replace("bru.getVar(", "pm.collectionVariables.get(").replace("res.body", "pm.response.json()").replace("expect(", "pm.expect(").replace("String(pm.response.json())", "pm.response.text()")
            request = {"method": case["method"], "url": case["url"], "description": description}
            if case["body"] is not None:
                request.update(header=[{"key": "Content-Type", "value": "application/json"}], body={"mode": "raw", "raw": json.dumps(case["body"])})
            script = f'pm.test("HTTP {case["status"]}", function() {{ pm.response.to.have.status({case["status"]}); }});\n'
            if case["checks"]:
                script += 'pm.test(' + json.dumps(case["name"]) + ', function(){\n' + convert(case["checks"]) + '\n});'
            events = [{"listen": "test", "script": {"type": "text/javascript", "exec": script.splitlines()}}]
            if case["before"]:
                events.insert(0, {"listen": "prerequest", "script": {"type": "text/javascript", "exec": convert(case["before"]).splitlines()}})
            exported.append({"name": f"{index:02d} {case['name']}", "request": request, "event": events})
        folders.append({"name": group, "item": exported})
    export = {"info": {"name": "Monster Tamers - integrazione", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
              "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}]},
              "variable": [{"key": "accessToken", "value": ""}, {"key": "gatewayUrl", "value": "https://localhost:5300"}, {"key": "catalogUrl", "value": "https://localhost:5300/api/v1/catalog"}], "item": folders}
    (ROOT / "docs/tests/integration.postman_collection.json").write_text(json.dumps(export, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({group: len(cases) for group, cases in GROUPS.items()}))


if __name__ == "__main__":
    normal_cases()
    fault_cases()
    recovery_cases()
    persistence_cases()
    generate()
