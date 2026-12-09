# Players: accepted data, XP, thresholds, and credit receipts without a database.
import copy
import pytest


@pytest.mark.parametrize("identifier", ["a", "Demo_1-test", "x" * 80])
def test_profile_accepts_valid_ids_and_names(services, identifier):
    # Also check the maximum ID length without creating a persistent profile.
    services["players"].rules.validate_profile(identifier, "Giocatore")


@pytest.mark.parametrize("identifier", [None, True, 1, "", "x" * 81, "bad!id", "a b", "a\n", "città"])
def test_profile_rejects_invalid_ids(services, identifier):
    # Each invalid ID produces invalid_player_id and status 400.
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_profile(identifier, "Giocatore")
    assert (caught.value.code, caught.value.status) == ("invalid_player_id", 400)


@pytest.mark.parametrize("name", ["A", "è un nome", "x" * 80, " Nome con spazi "])
def test_profile_accepts_printable_names(services, name):
    # Leading and trailing spaces are allowed; validation does not rewrite the name.
    services["players"].rules.validate_profile("player-1", name)


@pytest.mark.parametrize("name", [None, 12, True, "", "   ", "x" * 81, "a\nb", "a\tb", "a\x00b"])
def test_profile_rejects_empty_long_or_nonprintable_names(services, name):
    # Reject missing names, names that are too long, and names containing control characters.
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_profile("player-1", name)
    assert caught.value.code == "invalid_name"


@pytest.mark.parametrize("outcome, earned", [("win", 50), ("draw", 25), ("loss", 0)])
def test_players_maps_outcomes_to_xp(services, outcome, earned):
    # Players is the single source of truth for outcome-to-XP mapping.
    rules = services["players"].rules
    rules.validate_event("encounter-1", outcome)
    assert rules.xp_for_outcome(outcome) == earned


@pytest.mark.parametrize("outcome", ["unknown", None, [], 1, True])
def test_event_rejects_unknown_outcomes(services, outcome):
    # Players rejects unknown outcomes before recording XP.
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_event("encounter-1", outcome)
    assert caught.value.code == "invalid_outcome"


@pytest.mark.parametrize("identifier", [None, 1, "", "bad:id", "x" * 81])
def test_event_rejects_invalid_encounter_ids(services, identifier):
    # An event must have a nonempty ID in the expected format.
    rules = services["players"].rules
    with pytest.raises(rules.Problem) as caught:
        rules.validate_event(identifier, "win")
    assert caught.value.code == "invalid_encounter_id"


@pytest.mark.parametrize("total, expected", [(0, 150), (149, 150), (150, 300), (175, 300), (300, 450), (10**9, 1000000050)])
def test_next_reward_is_strictly_after_current_xp(services, total, expected):
    # Calculate the next threshold even when the total is exactly on a threshold.
    assert services["players"].rules.next_reward_at(total) == expected


@pytest.mark.parametrize("before, after, expected", [
    (0, 0, []), (0, 50, []), (100, 150, [150]), (125, 175, [150]),
    (150, 175, []), (275, 300, [300]), (125, 450, [150, 300, 450]),
])
def test_thresholds_are_crossings_not_remainders(services, before, after, expected):
    # Determine the expected result manually, including a credit crossing multiple thresholds.
    assert services["players"].rules.crossed_thresholds(before, after) == expected


@pytest.mark.parametrize("outcome, expected", [("win", (175, [150], False)), ("draw", (150, [150], False)), ("loss", (125, [], False))])
def test_new_event_adds_xp_without_consuming_rewards(services, outcome, expected):
    # The service calculates XP from the outcome and reports only newly crossed thresholds.
    assert services["players"].rules.credit_result(125, None, outcome) == expected


@pytest.mark.parametrize("current", [175, 300, 900])
def test_replayed_event_returns_its_historical_receipt(services, current):
    # Later credits do not change the response associated with an earlier event.
    previous = {"outcome": "win", "xp_earned": 50, "xp_after": 175}
    before = copy.deepcopy(previous)
    assert services["players"].rules.credit_result(current, previous, "win") == (175, [150], True)
    assert previous == before


@pytest.mark.parametrize("outcome", ["draw", "loss"])
def test_same_event_with_different_outcome_conflicts(services, outcome):
    # An existing event ID cannot be reused with a different outcome.
    rules = services["players"].rules
    previous = {"outcome": "win", "xp_earned": 50, "xp_after": 175}
    with pytest.raises(rules.Problem) as caught:
        rules.credit_result(300, previous, outcome)
    assert (caught.value.code, caught.value.status) == ("event_conflict", 409)
