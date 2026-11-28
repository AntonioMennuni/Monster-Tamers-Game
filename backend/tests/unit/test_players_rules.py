"""Giocatori: dati ammessi, XP, soglie e ricevute di accredito senza database."""
import copy
import pytest


@pytest.mark.parametrize("identifier", ["a", "Demo_1-test", "x" * 80])
def test_profile_accepts_valid_ids_and_names(services, identifier):
    """Controlla anche il limite massimo dell'ID, senza creare un profilo persistente."""
    services["players"].rules.validate_profile(identifier, "Giocatore")


@pytest.mark.parametrize("identifier", [None, True, 1, "", "x" * 81, "bad!id", "a b", "a\n", "città"])
def test_profile_rejects_invalid_ids(services, identifier):
    """Ogni ID non ammesso genera invalid_player_id e stato 400."""
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_profile(identifier, "Giocatore")
    assert (caught.value.code, caught.value.status) == ("invalid_player_id", 400)


@pytest.mark.parametrize("name", ["A", "è un nome", "x" * 80, " Nome con spazi "])
def test_profile_accepts_printable_names(services, name):
    """Gli spazi esterni restano ammessi: la validazione non riscrive il nome."""
    services["players"].rules.validate_profile("player-1", name)


@pytest.mark.parametrize("name", [None, 12, True, "", "   ", "x" * 81, "a\nb", "a\tb", "a\x00b"])
def test_profile_rejects_empty_long_or_nonprintable_names(services, name):
    """Nomi assenti, troppo lunghi o con caratteri di controllo vengono rifiutati."""
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_profile("player-1", name)
    assert caught.value.code == "invalid_name"


@pytest.mark.parametrize("outcome, earned", [("win", 50), ("draw", 25), ("loss", 0)])
def test_event_accepts_only_the_xp_for_its_outcome(services, outcome, earned):
    """Le sole coppie ammesse sono vittoria/50, pareggio/25 e sconfitta/0."""
    services["players"].rules.validate_event("encounter-1", outcome, earned)


@pytest.mark.parametrize("outcome, earned", [
    ("win", 25), ("draw", 50), ("loss", 1), ("loss", False), ("win", 50.0),
    ("win", "50"), ("win", -50), ("unknown", 0), (None, 0), ([], 0),
])
def test_event_rejects_arbitrary_xp_and_wrong_types(services, outcome, earned):
    """False e 0 si confrontano uguali in Python, ma il contratto richiede un intero."""
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_event("encounter-1", outcome, earned)
    assert caught.value.code == "invalid_xp"


@pytest.mark.parametrize("identifier", [None, 1, "", "bad:id", "x" * 81])
def test_event_rejects_invalid_encounter_ids(services, identifier):
    """Un evento deve avere un ID non vuoto e con il formato previsto."""
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_event(identifier, "win", 50)
    assert caught.value.code == "invalid_encounter_id"


@pytest.mark.parametrize("total, expected", [(0, 150), (149, 150), (150, 300), (175, 300), (300, 450), (10**9, 1000000050)])
def test_next_reward_is_strictly_after_current_xp(services, total, expected):
    """Calcola la prossima soglia anche quando il totale si trova esattamente su una soglia."""
    assert services["players"].rules.next_reward_at(total) == expected


@pytest.mark.parametrize("before, after, expected", [
    (0, 0, []), (0, 50, []), (100, 150, [150]), (125, 175, [150]),
    (150, 175, []), (275, 300, [300]), (125, 450, [150, 300, 450]),
])
def test_thresholds_are_crossings_not_remainders(services, before, after, expected):
    """Il risultato e deciso a mano, includendo un salto che attraversa piu soglie."""
    assert services["players"].rules.crossed_thresholds(before, after) == expected


@pytest.mark.parametrize("outcome, earned, expected", [("win", 50, (175, [150], False)), ("draw", 25, (150, [150], False)), ("loss", 0, (125, [], False))])
def test_new_event_adds_xp_without_consuming_rewards(services, outcome, earned, expected):
    """Il totale cresce secondo l'esito e segnala soltanto le nuove soglie."""
    assert services["players"].rules.credit_result(125, None, outcome, earned) == expected


@pytest.mark.parametrize("current", [175, 300, 900])
def test_replayed_event_returns_its_historical_receipt(services, current):
    """Gli accrediti successivi non cambiano la risposta associata al vecchio evento."""
    previous = {"outcome": "win", "xp_earned": 50, "xp_after": 175}
    before = copy.deepcopy(previous)
    assert services["players"].rules.credit_result(current, previous, "win", 50) == (175, [150], True)
    assert previous == before


@pytest.mark.parametrize("outcome, earned", [("draw", 25), ("loss", 0)])
def test_same_event_with_different_data_conflicts(services, outcome, earned):
    """Un ID di evento esistente non puo essere riusato per un esito differente."""
    rules = services["players"].rules
    previous = {"outcome": "win", "xp_earned": 50, "xp_after": 175}
    with pytest.raises(rules.Problem) as caught:
        rules.credit_result(300, previous, outcome, earned)
    assert (caught.value.code, caught.value.status) == ("event_conflict", 409)
