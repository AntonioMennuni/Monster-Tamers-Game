# Collection: ID formats, receipts, starter commons, and stat limits.
import copy
import pytest


@pytest.mark.parametrize("function, value, expected", [
    ("valid_player_id", "Player_1-2", True), ("valid_player_id", "p" * 80, True),
    ("valid_player_id", "p" * 81, False), ("valid_player_id", "a:b", False),
    ("valid_operation_id", "encounter:monster-1_threshold", True), ("valid_operation_id", "x" * 180, True),
    ("valid_operation_id", "x" * 181, False), ("valid_operation_id", "a/b", False),
    ("valid_monster_id", "diavolo-di-manchester-2", True), ("valid_monster_id", "x" * 100, True),
    ("valid_monster_id", "x" * 101, False), ("valid_monster_id", "Diavolo di Manchester", False),
    ("valid_monster_id", "a_b", False), ("valid_monster_id", "a\n", False),
])
def test_identifier_formats_and_length_limits(services, function, value, expected):
    # Check accepted formats and separate limits for players, operations, and monsters.
    assert getattr(services["us06"].rules, function)(value) is expected


@pytest.mark.parametrize("function", ["valid_player_id", "valid_operation_id", "valid_monster_id"])
@pytest.mark.parametrize("value", [None, False, 1, ""])
def test_identifiers_reject_missing_values_and_wrong_types(services, function, value):
    # Reject nulls, numbers, booleans, and empty strings.
    assert getattr(services["us06"].rules, function)(value) is False


@pytest.mark.parametrize("value, expected", [(0, True), (1, True), (1000000, True), (-1, False), (1000001, False), (True, False), (False, False), (1.0, False), ("1", False), (None, False)])
def test_upgrade_amount_requires_an_integer_in_range(services, value, expected):
    # Check accepted boundaries, out-of-range values, and invalid types.
    assert services["us06"].rules.valid_amount(value) is expected


# Expected values come from the game rules, not from a copy of the constant under test.
@pytest.mark.parametrize("rarity, expected", [
    ("comune", {"forza":200, "salute":300, "velocita":150, "resistenza":500}),
    ("raro", {"forza":400, "salute":500, "velocita":320, "resistenza":750}),
    ("epico", {"forza":600, "salute":750, "velocita":500, "resistenza":1000}),
])
def test_large_upgrades_stop_at_each_rarity_cap(services, rarity, expected):
    # A very large upgrade is capped at the four maxima for the selected rarity.
    monster = {"rarity": rarity, "forza":100, "salute":100, "velocita":100, "resistenza":100}
    before = copy.deepcopy(monster)
    updated, maxed = services["us06"].rules.upgraded_stats(monster, 10000)
    assert updated == expected
    assert maxed is True
    assert monster == before


@pytest.mark.parametrize("amount", [0, 10])
def test_normal_upgrades_change_all_stats_by_same_amount(services, amount):
    # Zero preserves stats; a valid upgrade is added to every stat.
    monster = {"rarity":"comune", "forza":100, "salute":120, "velocita":80, "resistenza":200}
    updated, maxed = services["us06"].rules.upgraded_stats(monster, amount)
    assert updated == {"forza":100+amount, "salute":120+amount, "velocita":80+amount, "resistenza":200+amount}
    assert maxed is False


def test_one_capped_stat_does_not_mean_fully_maxed(services):
    # Strength and speed reach their caps while health and stamina can still increase.
    updated, maxed = services["us06"].rules.upgraded_stats(
        {"rarity":"comune", "forza":199, "salute":100, "velocita":149, "resistenza":200}, 10)
    assert updated == {"forza":200, "salute":110, "velocita":150, "resistenza":210}
    assert maxed is False


def test_already_maxed_monster_stays_unchanged(services):
    # A fully upgraded monster keeps its values and maxed state.
    stats = {"forza":200, "salute":300, "velocita":150, "resistenza":500}
    assert services["us06"].rules.upgraded_stats(dict(stats, rarity="comune"), 10) == (stats, True)


def test_fingerprint_ignores_dictionary_key_order(services):
    # Changing only key order must not change which receipt is recognized.
    rules = services["us06"].rules
    left = {"operation_id":"op-1", "amount":10}
    right = {"amount":10, "operation_id":"op-1"}
    assert rules.fingerprint("upgrade:a", left) == rules.fingerprint("upgrade:a", right)


@pytest.mark.parametrize("kind, body", [("upgrade:b", {"operation_id":"op-1", "amount":10}), ("reward", {"operation_id":"op-1", "amount":10}), ("upgrade:a", {"operation_id":"op-1", "amount":11})])
def test_fingerprint_distinguishes_resource_kind_and_data(services, kind, body):
    # Reusing an operation_id for another monster or different data must be detected.
    rules = services["us06"].rules
    assert rules.fingerprint(kind, body) != rules.fingerprint("upgrade:a", {"operation_id":"op-1", "amount":10})


def test_starters_are_distinct_commons_and_do_not_mutate_catalog(services):
    # Starter selection contains three distinct common monsters and preserves catalog data.
    items = [{"id":str(i), "rarity":"comune"} for i in range(6)] + [{"id":"rare", "rarity":"raro"}]
    before = copy.deepcopy(items)
    selected = services["us06"].rules.select_starters(items, 3)
    assert len(selected) == 3
    assert len({item["id"] for item in selected}) == 3
    assert all(item["rarity"] == "comune" for item in selected)
    assert all(item in items for item in selected)
    assert items == before


@pytest.mark.parametrize("items", [None, {}, "catalog"])
def test_starters_reject_a_catalog_that_is_not_a_list(services, items):
    # Content with the wrong type must not be used to select common monsters.
    with pytest.raises(ValueError, match="invalid catalog"):
        services["us06"].rules.select_starters(items, 3)


@pytest.mark.parametrize("items", [[], [{"id":"a", "rarity":"comune"}], [{"id":str(i), "rarity":"epico"} for i in range(5)]])
def test_starters_require_enough_commons(services, items):
    # An empty catalog or one with too few common monsters cannot initialize a collection.
    with pytest.raises(ValueError, match="too few common"):
        services["us06"].rules.select_starters(items, 3)
