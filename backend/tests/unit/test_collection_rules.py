"""Collezione: formati degli ID, ricevute, comuni iniziali e limiti delle statistiche."""
import copy
import pytest


@pytest.mark.parametrize("function, value, expected", [
    ("valid_player_id", "Player_1-2", True), ("valid_player_id", "p" * 80, True),
    ("valid_player_id", "p" * 81, False), ("valid_player_id", "a:b", False),
    ("valid_operation_id", "encounter:monster-1_threshold", True), ("valid_operation_id", "x" * 180, True),
    ("valid_operation_id", "x" * 181, False), ("valid_operation_id", "a/b", False),
    ("valid_monster_id", "braciacoda-2", True), ("valid_monster_id", "x" * 100, True),
    ("valid_monster_id", "x" * 101, False), ("valid_monster_id", "Braciacoda", False),
    ("valid_monster_id", "a_b", False), ("valid_monster_id", "a\n", False),
])
def test_identifier_formats_and_length_limits(services, function, value, expected):
    """Confronta formati ammessi e limiti diversi per giocatore, operazione e mostro."""
    assert getattr(services["us06"].rules, function)(value) is expected


@pytest.mark.parametrize("function", ["valid_player_id", "valid_operation_id", "valid_monster_id"])
@pytest.mark.parametrize("value", [None, False, 1, ""])
def test_identifiers_reject_missing_values_and_wrong_types(services, function, value):
    """Rifiuta valori nulli, numeri, booleani e stringhe vuote."""
    assert getattr(services["us06"].rules, function)(value) is False


@pytest.mark.parametrize("value, expected", [(0, True), (1, True), (1000000, True), (-1, False), (1000001, False), (True, False), (False, False), (1.0, False), ("1", False), (None, False)])
def test_upgrade_amount_requires_an_integer_in_range(services, value, expected):
    """Controlla gli estremi ammessi, i valori fuori intervallo e i tipi sbagliati."""
    assert services["us06"].rules.valid_amount(value) is expected


# I valori attesi sono quelli delle regole, non una copia della costante sotto prova.
@pytest.mark.parametrize("rarity, expected", [
    ("comune", {"forza":200, "salute":300, "velocita":150, "resistenza":500}),
    ("raro", {"forza":400, "salute":500, "velocita":320, "resistenza":750}),
    ("epico", {"forza":600, "salute":750, "velocita":500, "resistenza":1000}),
])
def test_large_upgrades_stop_at_each_rarity_cap(services, rarity, expected):
    """Un aumento enorme si ferma ai quattro massimali della rarita scelta."""
    monster = {"rarity": rarity, "forza":100, "salute":100, "velocita":100, "resistenza":100}
    before = copy.deepcopy(monster)
    updated, maxed = services["us06"].rules.upgraded_stats(monster, 10000)
    assert updated == expected
    assert maxed is True
    assert monster == before


@pytest.mark.parametrize("amount", [0, 10])
def test_normal_upgrades_change_all_stats_by_same_amount(services, amount):
    """Zero conserva i valori; un aumento valido si somma a tutte le statistiche."""
    monster = {"rarity":"comune", "forza":100, "salute":120, "velocita":80, "resistenza":200}
    updated, maxed = services["us06"].rules.upgraded_stats(monster, amount)
    assert updated == {"forza":100+amount, "salute":120+amount, "velocita":80+amount, "resistenza":200+amount}
    assert maxed is False


def test_one_capped_stat_does_not_mean_fully_maxed(services):
    """Forza e velocita si fermano al limite; salute e resistenza crescono ancora."""
    updated, maxed = services["us06"].rules.upgraded_stats(
        {"rarity":"comune", "forza":199, "salute":100, "velocita":149, "resistenza":200}, 10)
    assert updated == {"forza":200, "salute":110, "velocita":150, "resistenza":210}
    assert maxed is False


def test_already_maxed_monster_stays_unchanged(services):
    """Un mostro completamente potenziato conserva valori e stato maxed."""
    stats = {"forza":200, "salute":300, "velocita":150, "resistenza":500}
    assert services["us06"].rules.upgraded_stats(dict(stats, rarity="comune"), 10) == (stats, True)


def test_fingerprint_ignores_dictionary_key_order(services):
    """Cambiare soltanto ordine delle chiavi non deve cambiare la ricevuta riconosciuta."""
    rules = services["us06"].rules
    left = {"operation_id":"op-1", "amount":10}
    right = {"amount":10, "operation_id":"op-1"}
    assert rules.fingerprint("upgrade:a", left) == rules.fingerprint("upgrade:a", right)


@pytest.mark.parametrize("kind, body", [("upgrade:b", {"operation_id":"op-1", "amount":10}), ("reward", {"operation_id":"op-1", "amount":10}), ("upgrade:a", {"operation_id":"op-1", "amount":11})])
def test_fingerprint_distinguishes_resource_kind_and_data(services, kind, body):
    """Stesso operation_id su un altro mostro o con dati diversi deve essere riconoscibile."""
    rules = services["us06"].rules
    assert rules.fingerprint(kind, body) != rules.fingerprint("upgrade:a", {"operation_id":"op-1", "amount":10})


def test_starters_are_distinct_commons_and_do_not_mutate_catalog(services):
    """La scelta iniziale contiene tre comuni diversi e conserva i dati del catalogo."""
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
    """Un contenuto del tipo sbagliato non viene usato per estrarre i comuni."""
    with pytest.raises(ValueError, match="invalid catalog"):
        services["us06"].rules.select_starters(items, 3)


@pytest.mark.parametrize("items", [[], [{"id":"a", "rarity":"comune"}], [{"id":str(i), "rarity":"epico"} for i in range(5)]])
def test_starters_require_enough_commons(services, items):
    """Un catalogo vuoto o con pochi comuni non consente una collezione iniziale."""
    with pytest.raises(ValueError, match="too few common"):
        services["us06"].rules.select_starters(items, 3)
