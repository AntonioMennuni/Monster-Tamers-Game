# Test one Collection function at a time: receipts, transactions, and duplicate detection.
import json
import mysql.connector
import pytest
from unit_support import Cursor, Connection
from common import crypto


@pytest.fixture
def effect_body():
    return {"operation_id":"encounter:a", "amount":10}


@pytest.mark.parametrize("body, code", [(None,"invalid_request"), ([],"invalid_request"), ({},"invalid_request"), ({"operation_id":"a","amount":1,"extra":2},"invalid_request"), ({"operation_id":"bad/id","amount":1},"invalid_operation_id")])
def test_invalid_effect_is_rejected_before_opening_the_database(services, monkeypatch, body, code):
    # An invalid request must be rejected before touching the database.
    module = services["us06"].effects
    def forbidden(*args, **kwargs):
        pytest.fail("La validazione doveva terminare prima di aprire una connessione")
    monkeypatch.setattr(module.db, "connect", forbidden)
    # effects uses jsonify but does not create its own Flask application.
    with services["us06"].app.app.app_context():
        response, status = module.apply("p", body, "upgrade:a", ["amount"], forbidden)
    assert (response.get_json()["error"], status) == (code, 400)


@pytest.mark.parametrize("scenario, expected_code, expected_status", [("missing","collection_not_found",404), ("conflict","operation_conflict",409), ("repeat",None,201)])
def test_receipts_prevent_reapplying_an_effect(services, monkeypatch, effect_body, scenario, expected_code, expected_status):
    # Distinguish a missing collection, a conflict, and returning the previous receipt.
    module = services["us06"].effects
    receipt = {"fingerprint":services["us06"].rules.fingerprint("upgrade:a", effect_body), "response_json":crypto.seal_json({"saved":True}, "receipt:p:" + effect_body["operation_id"]), "http_status":201}
    if scenario == "conflict":
        receipt["fingerprint"] = "different"
    cursor = Cursor([None] if scenario == "missing" else [{"player_id":"p"}, receipt])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    def forbidden(cursor):
        pytest.fail("Una ricevuta esistente o una collezione assente non devono eseguire l'effetto")
    with services["us06"].app.app.app_context():
        response, status = module.apply("p", effect_body, "upgrade:a", ["amount"], forbidden)
    assert status == expected_status
    if scenario == "repeat":
        assert response.get_json() == {"saved":True}
    else:
        assert response.get_json()["error"] == expected_code
    assert (connection.commits, connection.rollbacks) == ((1,0) if scenario == "repeat" else (0,1))
    assert connection.closed


@pytest.mark.parametrize("status", [200, 201, 400, 409])
def test_new_effect_commits_a_receipt_only_on_success(services, monkeypatch, effect_body, status):
    # A successful effect also saves its receipt; an error rolls back the transaction.
    module = services["us06"].effects
    cursor = Cursor([{"player_id":"p"}, None])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    calls = []
    def action(actual_cursor):
        calls.append(actual_cursor)
        return {"result":"action"}, status
    with services["us06"].app.app.app_context():
        response, actual_status = module.apply("p", effect_body, "upgrade:a", ["amount"], action)
    assert response.get_json() == {"result":"action"}
    assert actual_status == status
    assert calls == [cursor]
    receipts = [params for query, params in cursor.queries if "INSERT INTO effect_receipts" in query]
    assert len(receipts) == (1 if status < 400 else 0)
    if receipts:
        assert receipts[0][0:2] == ("p", effect_body["operation_id"])
        assert crypto.unseal_json(receipts[0][3], "receipt:p:" + effect_body["operation_id"]) == {"result":"action"}
        assert receipts[0][4] == status
    assert (connection.commits, connection.rollbacks) == ((1,0) if status < 400 else (0,1))
    assert connection.closed


def test_database_failure_rolls_back_and_releases_resources(services, monkeypatch, effect_body):
    # A query error rolls back the transaction and closes the connection.
    module = services["us06"].effects
    cursor = Cursor(error=mysql.connector.Error("lost connection"))
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    with services["us06"].app.app.app_context():
        response, status = module.apply("p", effect_body, "upgrade:a", ["amount"], lambda c: ({},200))
    assert (response.get_json()["error"], status) == ("collection_unavailable",503)
    assert (connection.commits, connection.rollbacks) == (0,1)
    assert connection.closed


def test_failure_to_open_database_returns_service_unavailable(services, monkeypatch, effect_body):
    # Opening the connection can fail before a cursor exists.
    module = services["us06"].effects
    def unavailable():
        raise mysql.connector.Error("cannot connect")
    monkeypatch.setattr(module.db, "connect", unavailable)
    with services["us06"].app.app.app_context():
        response, status = module.apply("p", effect_body, "upgrade:a", ["amount"], lambda c: ({},200))
    assert (response.get_json()["error"], status) == ("collection_unavailable",503)


def test_failure_to_create_cursor_rolls_back_open_connection(services, monkeypatch, effect_body):
    # If the connection opens but cursor creation fails, the connection must still close.
    module = services["us06"].effects
    class UnavailableCursor(Connection):
        def cursor(self, **kwargs):
            raise mysql.connector.Error("cursor unavailable")
    connection = UnavailableCursor(Cursor())
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    with services["us06"].app.app.app_context():
        response, status = module.apply("p", effect_body, "upgrade:a", ["amount"], lambda c: ({},200))
    assert (response.get_json()["error"], status) == ("collection_unavailable",503)
    assert connection.rollbacks == 1 and connection.closed


def test_batch_upgrade_commits_all_monsters_and_receipts_together(services, monkeypatch):
    # The batch updates all monsters and saves receipts in one transaction.
    module = services["us06"].effects
    rows = [
        {"player_id":"p"}, None,
        {"rarity":"comune", "forza":100, "salute":100, "velocita":100, "resistenza":100},
        None,
        {"rarity":"raro", "forza":200, "salute":200, "velocita":200, "resistenza":200},
    ]
    cursor = Cursor(rows)
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    body = {"items":[
        {"operation_id":"enc-1:a", "monster_id":"a", "amount":5},
        {"operation_id":"enc-1:b", "monster_id":"b", "amount":10},
    ]}
    with services["us06"].app.app.app_context():
        response, status = module.upgrade_batch("p", body)
    result = response.get_json()
    assert status == 200
    assert [item["stats"]["forza"] for item in result["items"]] == [105, 210]
    assert len([q for q, _ in cursor.queries if q.startswith("UPDATE")]) == 2
    assert len([q for q, _ in cursor.queries if "INSERT INTO effect_receipts" in q]) == 2
    assert connection.commits == 1 and connection.rollbacks == 0 and connection.closed


def test_batch_upgrade_rolls_back_every_change_if_a_later_monster_is_missing(services, monkeypatch):
    # An unowned monster rolls back upgrades applied earlier in the batch.
    module = services["us06"].effects
    cursor = Cursor([
        {"player_id":"p"}, None,
        {"rarity":"comune", "forza":100, "salute":100, "velocita":100, "resistenza":100},
        None, None,
    ])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    body = {"items":[
        {"operation_id":"enc-2:a", "monster_id":"a", "amount":5},
        {"operation_id":"enc-2:missing", "monster_id":"missing", "amount":5},
    ]}
    with services["us06"].app.app.app_context():
        response, status = module.upgrade_batch("p", body)
    assert status == 404 and response.get_json()["error"] == "owned_monster_not_found"
    assert any(q.startswith("UPDATE") for q, _ in cursor.queries)
    assert connection.commits == 0 and connection.rollbacks == 1 and connection.closed


def test_batch_upgrade_reuses_existing_single_upgrade_receipt(services, monkeypatch):
    # A batch retry reuses a single receipt previously created with the same stable ID.
    module = services["us06"].effects
    body = {"items":[{"operation_id":"enc-3:a", "monster_id":"a", "amount":5}]}
    previous_result = {"player_id":"p", "monster_id":"a", "amount":5,
                       "stats":{"forza":105, "salute":105, "velocita":105, "resistenza":105}, "maxed":False}
    fingerprint = module.rules.fingerprint("upgrade:a", {"operation_id":"enc-3:a", "amount":5})
    receipt = {"fingerprint":fingerprint,
               "response_json":crypto.seal_json(previous_result, "receipt:p:enc-3:a"), "http_status":200}
    cursor = Cursor([{"player_id":"p"}, receipt])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    with services["us06"].app.app.app_context():
        response, status = module.upgrade_batch("p", body)
    assert status == 200 and response.get_json()["items"] == [previous_result]
    assert not any(q.startswith("UPDATE") or q.startswith("INSERT") for q, _ in cursor.queries)
    assert connection.commits == 1 and connection.rollbacks == 0 and connection.closed
