"""Validazioni e decisioni delle funzioni applicative, con cursori e chiamate locali controllati."""
from contextlib import contextmanager
import json
import pytest
from unit_support import Cursor, Connection
from common import crypto


@pytest.mark.parametrize("previous, expected_total, expected_thresholds, writes", [
    (None,175,[150],2),
    ({"outcome":"win","xp_earned":50,"xp_after":175},175,[150],0),
])
def test_award_xp_writes_only_new_events(services, monkeypatch, previous, expected_total, expected_thresholds, writes):
    """Controlla il collegamento fra regole e transazione: un replay non esegue UPDATE o INSERT."""
    module = services["players"].app
    cursor = Cursor([{"xp":125 if previous is None else 300}, previous])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    with module.app.test_request_context("/", method="POST", json={"encounter_id":"e", "outcome":"win", "xp_earned":50}):
        response, status = module.award_xp("p")
    assert status == 200
    assert response.get_json() == {"player_id":"p", "encounter_id":"e", "xp_earned":50, "xp_after":expected_total, "reward_thresholds":expected_thresholds}
    assert len([q for q,p in cursor.queries if q.startswith(("UPDATE", "INSERT"))]) == writes
    assert connection.commits == 1 and cursor.closed and connection.closed


def test_award_xp_conflict_rolls_back_without_writes(services, monkeypatch):
    """Il conflitto annulla la transazione senza UPDATE o INSERT degli XP."""
    module = services["players"].app
    cursor = Cursor([{"xp":300}, {"outcome":"win","xp_earned":50,"xp_after":175}])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    with module.app.test_request_context("/", method="POST", json={"encounter_id":"e", "outcome":"draw", "xp_earned":25}):
        with pytest.raises(module.Problem) as caught:
            module.award_xp("p")
    assert caught.value.code == "event_conflict"
    assert connection.rollbacks == 1 and connection.commits == 0
    assert not any(q.startswith(("UPDATE", "INSERT")) for q,p in cursor.queries)


def action_without_receipts(module, monkeypatch, cursor):
    """La ricevuta ha test propri: qui isoliamo soltanto l'azione reward o upgrade."""
    monkeypatch.setattr(module, "apply", lambda player, body, kind, fields, action: action(cursor))


@pytest.mark.parametrize("amount", [-1, True, 1000001])
def test_upgrade_rejects_bad_amount_before_reading_the_monster(services, monkeypatch, amount):
    """Un aumento non valido viene rifiutato prima della lettura del mostro."""
    module = services["us06"].effects
    cursor = Cursor()
    action_without_receipts(module, monkeypatch, cursor)
    payload, status = module.upgrade("p", "a", {"amount":amount})
    assert (payload["error"], status) == ("invalid_amount", 400)
    assert cursor.queries == []


def test_upgrade_does_not_update_an_unowned_monster(services, monkeypatch):
    """Se il mostro non appartiene al giocatore, termina con 404 senza UPDATE."""
    module = services["us06"].effects
    cursor = Cursor([None])
    action_without_receipts(module, monkeypatch, cursor)
    payload, status = module.upgrade("p", "a", {"amount":10})
    assert (payload["error"], status) == ("owned_monster_not_found", 404)
    assert not any(q.startswith("UPDATE") for q,p in cursor.queries)


def test_upgrade_persists_capped_values_for_the_right_player_and_monster(services, monkeypatch):
    """Controlla valori limitati, stato maxed e identita della riga aggiornata."""
    module = services["us06"].effects
    cursor = Cursor([{"rarity":"comune", "forza":195,"salute":295,"velocita":145,"resistenza":495}])
    action_without_receipts(module, monkeypatch, cursor)
    payload, status = module.upgrade("p", "a", {"amount":10})
    assert status == 200 and payload["maxed"] is True
    assert payload["stats"] == {"forza":200,"salute":300,"velocita":150,"resistenza":500}
    assert cursor.queries[-1][1] == (200,300,150,500,"p","a")


@pytest.mark.parametrize("already_owned", [False, True])
def test_reward_inserts_only_monsters_not_already_owned(services, monkeypatch, already_owned):
    """Una consegna valida inserisce il premio; un mostro posseduto produce conflitto."""
    module = services["us06"].effects
    cursor = Cursor([{"monster_id":"prize"} if already_owned else None])
    action_without_receipts(module, monkeypatch, cursor)
    prize = {"id":"prize", "rarity":"raro"}
    inserted, requested = [], []
    def catalog(path):
        requested.append(path)
        return prize, None
    payload, status = module.reward("p", {"monster_id":"prize"}, catalog, lambda *args: inserted.append(args))
    assert requested == ["/monsters/prize"]
    if already_owned:
        assert (payload["error"], status) == ("monster_already_owned",409)
        assert inserted == []
    else:
        assert (payload, status) == ({"player_id":"p","monster":prize},201)
        assert inserted == [(cursor,"p",prize)]


def test_reward_propagates_catalog_failure_without_inserting(services, monkeypatch):
    """Un errore del Catalogo interrompe la consegna senza aggiungere il mostro."""
    module = services["us06"].effects
    cursor = Cursor()
    action_without_receipts(module, monkeypatch, cursor)
    with services["us06"].app.app.app_context():
        from flask import jsonify
        failure = jsonify(error="catalog_unavailable"), 502
        payload, status = module.reward("p", {"monster_id":"prize"}, lambda path: (None,failure), lambda *args: pytest.fail("Inserimento inatteso"))
    assert (payload["error"], status) == ("catalog_unavailable",502)
    assert cursor.queries == []


def test_reward_validates_monster_id_before_catalog_lookup(services, monkeypatch):
    """Un ID malformato termina prima di consultare il Catalogo."""
    module = services["us06"].effects
    cursor = Cursor()
    action_without_receipts(module, monkeypatch, cursor)
    def forbidden(*args):
        pytest.fail("Un ID invalido non deve consultare il catalogo")
    payload, status = module.reward("p", {"monster_id":"bad/id"}, forbidden, forbidden)
    assert (payload["error"], status) == ("invalid_monster_id",400)


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "limit=x", "offset=-1", "offset=x"])
def test_invalid_history_pagination_is_rejected_before_database(services, monkeypatch, query):
    """Limiti fuori intervallo e offset invalidi vengono rifiutati prima delle query."""
    module = services["us14"].app
    monkeypatch.setattr(module, "remote", lambda *a, **kw: {})
    monkeypatch.setattr(module.db, "session", lambda *a: pytest.fail("Non deve essere aperta una sessione"))
    with module.app.test_request_context("/?" + query):
        with pytest.raises(module.Problem) as caught:
            module.history("p")
    assert (caught.value.code, caught.value.status) == ("invalid_pagination",400)


@pytest.mark.parametrize("query, limit, offset", [("",20,0), ("limit=1&offset=0",1,0), ("limit=100&offset=2",100,2)])
def test_history_accepts_default_and_boundary_pagination(services, monkeypatch, query, limit, offset):
    """Verifica valori predefiniti ed estremi 1 e 100, oltre all'offset richiesto."""
    module = services["us14"].app
    cursor = Cursor([{"count":0}])
    @contextmanager
    def session():
        yield cursor
    monkeypatch.setattr(module.db, "session", session)
    monkeypatch.setattr(module, "remote", lambda *a, **kw: {})
    with module.app.test_request_context("/?" + query):
        response, status = module.history("p")
    assert status == 200
    assert response.get_json() == {"items":[],"count":0,"limit":limit,"offset":offset}
    assert cursor.queries[-1][1] == ("p",limit,offset)


@pytest.mark.parametrize("request_id", [None, True, "", "x" * 81, "bad:id"])
def test_new_encounter_rejects_bad_request_id_before_database(services, request_id):
    """Un request_id non valido non deve aprire una sessione del database."""
    module = services["us14"].app
    with module.app.test_request_context("/", method="POST", json={"request_id":request_id}):
        with pytest.raises(module.Problem) as caught:
            module.start_encounter("p")
    assert caught.value.code == "invalid_request_id"


def test_starting_same_request_uses_saved_encounter_without_reroll(services, monkeypatch):
    """Un request_id ripetuto restituisce il risultato salvato senza attese o nuove chiamate."""
    module = services["us14"].app
    saved = {"encounter_id":"e", "player_id":"p", "status":"completed"}
    cursor = Cursor([{"encounter_id":"e", "player_id":"p", "payload":crypto.seal_json(saved, "encounter:e")}])
    @contextmanager
    def session(player):
        assert player == "p"
        yield cursor
    monkeypatch.setattr(module.db, "session", session)
    monkeypatch.setattr(module, "finished_response", lambda cursor, existing: existing)
    monkeypatch.setattr(module, "remote", lambda *a, **kw: pytest.fail("Un replay non deve chiamare dipendenze"))
    monkeypatch.setattr(module.time, "sleep", lambda *a: pytest.fail("Un replay non deve attendere un nuovo incontro"))
    with module.app.test_request_context("/", method="POST", json={"request_id":"repeat"}):
        assert module.start_encounter("p") == saved


@pytest.mark.parametrize("folder", ["players", "us06", "us10", "us14"])
@pytest.mark.parametrize("ready, expected_status, expected_state", [(False,503,"starting"), (True,200,"ok")])
def test_readiness_only_reports_ok_after_initialization(services, monkeypatch, folder, ready, expected_status, expected_state):
    """La funzione health riflette il flag di avvio senza interrogare database o rete."""
    module = services[folder].app
    monkeypatch.setattr(module, "READY", ready)
    with module.app.app_context():
        response, status = module.health()
    assert status == expected_status
    assert response.get_json() == {"status":expected_state}
