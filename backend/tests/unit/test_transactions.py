# Resource cleanup and locks: test the Python code, not the MySQL engine.
import pytest
from unit_support import Cursor, Connection


@pytest.mark.parametrize("fail", [False, True])
def test_player_transaction_commits_or_rolls_back_and_always_closes(services, monkeypatch, fail):
    # Success commits and errors roll back; both paths close the resources.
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
    # Release an acquired lock even when the action raises an error.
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
    # A lock that was not acquired blocks the action and must not be released by this session.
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
    # A read-only session opens and closes resources without acquiring a player lock.
    module = services["us14"].db
    cursor = Cursor()
    connection = Connection(cursor)
    monkeypatch.setattr(module, "connect", lambda: connection)
    with module.session() as actual:
        assert actual is cursor
    assert cursor.queries == []
    assert cursor.closed and connection.closed


def test_player_lock_is_case_insensitive(services, monkeypatch):
    # The same MySQL identity must not obtain separate locks when letter case changes.
    module = services["us14"].db
    keys = []
    for identifier in ("Player-A", "player-a"):
        cursor = Cursor([{"acquired":1}, None])
        monkeypatch.setattr(module, "connect", lambda: Connection(cursor))
        with module.session(identifier):
            pass
        keys.append(cursor.queries[0][1])
    assert keys[0] == keys[1]
