"""Chiusura delle risorse e lock: controlliamo il codice Python, non il motore MySQL."""
import pytest
from unit_support import Cursor, Connection


@pytest.mark.parametrize("fail", [False, True])
def test_player_transaction_commits_or_rolls_back_and_always_closes(services, monkeypatch, fail):
    """Il successo fa commit, l'errore fa rollback; entrambe le strade chiudono le risorse."""
    module = services["players"].db
    cursor = Cursor()
    connection = Connection(cursor)
    monkeypatch.setattr(module, "connect", lambda: connection)
    if fail:
        with pytest.raises(ValueError, match="action failed"):
            with module.transaction() as actual:
                assert actual is cursor
                raise ValueError("action failed")
    else:
        with module.transaction() as actual:
            assert actual is cursor
    assert (connection.commits, connection.rollbacks) == ((0,1) if fail else (1,0))
    assert cursor.closed and connection.closed


@pytest.mark.parametrize("fail", [False, True])
def test_encounter_session_releases_player_lock_even_on_error(services, monkeypatch, fail):
    """Il lock acquisito deve essere rilasciato anche se l'azione solleva un errore."""
    module = services["us14"].db
    cursor = Cursor([{"acquired":1}, {"released":1}])
    connection = Connection(cursor)
    monkeypatch.setattr(module, "connect", lambda: connection)
    if fail:
        with pytest.raises(ValueError):
            with module.session("Player-A"):
                raise ValueError("action failed")
    else:
        with module.session("Player-A") as actual:
            assert actual is cursor
    assert "GET_LOCK" in cursor.queries[0][0]
    assert "RELEASE_LOCK" in cursor.queries[-1][0]
    assert cursor.queries[0][1] == cursor.queries[-1][1]
    assert cursor.closed and connection.closed


@pytest.mark.parametrize("acquired", [0, None])
def test_busy_player_does_not_execute_action_or_release_someone_elses_lock(services, monkeypatch, acquired):
    """Un lock non acquisito blocca l'azione e non viene rilasciato da questa sessione."""
    module = services["us14"].db
    cursor = Cursor([{"acquired":acquired}])
    connection = Connection(cursor)
    monkeypatch.setattr(module, "connect", lambda: connection)
    with pytest.raises(module.Busy):
        with module.session("p"):
            pytest.fail("Un lock non acquisito non deve consentire l'azione")
    assert len(cursor.queries) == 1
    assert cursor.closed and connection.closed


def test_read_only_session_needs_no_player_lock(services, monkeypatch):
    """Una sessione di sola lettura apre e chiude le risorse senza lock del giocatore."""
    module = services["us14"].db
    cursor = Cursor()
    connection = Connection(cursor)
    monkeypatch.setattr(module, "connect", lambda: connection)
    with module.session() as actual:
        assert actual is cursor
    assert cursor.queries == []
    assert cursor.closed and connection.closed


def test_player_lock_is_case_insensitive(services, monkeypatch):
    """La stessa identita MySQL non deve ottenere due lock cambiando maiuscole."""
    module = services["us14"].db
    keys = []
    for identifier in ("Player-A", "player-a"):
        cursor = Cursor([{"acquired":1}, None])
        monkeypatch.setattr(module, "connect", lambda: Connection(cursor))
        with module.session(identifier):
            pass
        keys.append(cursor.queries[0][1])
    assert keys[0] == keys[1]
