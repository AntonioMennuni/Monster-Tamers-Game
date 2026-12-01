"""Test pytest delle regole del gioco, senza server, rete, Docker o database.

Ogni funzione test_ prepara dati, chiama una regola e verifica il risultato con
assert. pytest.raises verifica le eccezioni attese. parametrize ripete una
funzione per ogni combinazione indicata e mostra un risultato per ciascuna.
Le fixture restituiscono dati nuovi a ogni test, evitando modifiche condivise.
"""
import copy
import importlib.util
from itertools import combinations
from pathlib import Path

import pytest

# Carichiamo soltanto rules.py, senza avviare Flask o importare il servizio intero.
# Il percorso parte da questo file, quindi non dipende dalla cartella del terminale.
MODULE_PATH = Path(__file__).resolve().parents[2] / "us14" / "rules.py"
spec = importlib.util.spec_from_file_location("game_rules", MODULE_PATH)
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


def monster(identifier, value=100, rarity="comune"):
    """Crea un mostro fittizio: tutte le statistiche valgono value, salvo modifiche del test."""
    return {"id": identifier, "name": identifier, "rarity": rarity,
            "stats": {key: value for key in ("forza", "salute", "velocita", "resistenza")}}


@pytest.fixture
def owned():
    """Una collezione nuova per ogni test che richiede il parametro owned."""
    return [monster("a"), monster("b"), monster("c")]


@pytest.fixture
def catalog():
    """Un candidato per rarità, per riconoscere esattamente il premio selezionato."""
    return [monster("a"), monster("b", 100, "raro"), monster("c", 100, "epico")]


def test_weighted_score_against_hand_calculation():
    """Confronta il punteggio con 152, calcolato a mano prima dell'esecuzione."""
    item = monster("braciacoda")
    item["stats"] = {"forza": 95, "salute": 170, "velocita": 70, "resistenza": 260}
    # Attesa: (665 + 1020 + 210 + 1300) / 21 = 152,142857... -> 152.
    assert rules.score(item) == 152


# pytest esegue tre casi separati: uno per ciascun valore di rarity.
@pytest.mark.parametrize("rarity", ["comune", "raro", "epico"])
def test_rarity_does_not_multiply_score(rarity):
    """A statistiche uguali, cambiare solo rarità lascia invariato il punteggio."""
    assert rules.score(monster("a", 100, rarity)) == 100


@pytest.mark.parametrize("numerator, denominator, expected", [
    (5, 2, 3), (49, 100, 0), (50, 100, 1), (51, 100, 1), (0, 100, 0),
])
def test_rounding_is_half_up_not_bankers_rounding(numerator, denominator, expected):
    """Verifica valori prima, sulla e dopo la soglia; 0,5 diventa 1 e 2,5 diventa 3."""
    assert rules.round_ratio(numerator, denominator) == expected


def test_each_monster_is_rounded_before_team_sum():
    """Distingue la somma dei punteggi arrotondati dall'arrotondamento della somma."""
    a, b = monster("a", 0), monster("b", 0)
    a["stats"]["forza"] = 1  # Punteggio grezzo: 7/21 = 0,333...; arrotondato singolarmente diventa 0.
    b["stats"]["salute"] = 1  # Punteggio grezzo: 6/21 = 0,286...; arrotondato singolarmente diventa 0.
    # La regola somma i punteggi individuali gia arrotondati: 0 + 0 = 0.
    # Se si sommassero prima i contributi e si arrotondasse solo alla fine,
    # (7 + 6)/21 = 0,619... diventerebbe invece 1: il test distingue i due metodi.
    result = rules.resolve([a, b], [monster("enemy-a", 1), monster("enemy-b", 1)])
    assert result["player_score"] == 0
    assert result["opponent_score"] == 2


@pytest.mark.parametrize("ids", [["a"], ["b", "a"], ["c", "b", "a"]], ids=["1v1", "2v2", "3v3"])
def test_valid_team_sizes_and_requested_order(owned, ids):
    """Squadre di uno, due e tre mostri posseduti mantengono l'ordine scelto."""
    assert [m["id"] for m in rules.validate_team(ids, owned)] == ids


def test_empty_draft_can_be_saved_but_not_fight(owned):
    """Una bozza vuota si può salvare, ma viene rifiutata prima di un incontro."""
    assert rules.validate_team([], owned, allow_empty=True) == []
    # Il blocco passa soltanto se questa chiamata solleva ValueError.
    with pytest.raises(ValueError):
        rules.validate_team([], owned)


@pytest.mark.parametrize("ids", [["a", "a"], ["not-owned"], ["a", "b", "c", "d"]],
                         ids=["duplicati", "non-posseduto", "oltre-tre"])
def test_reject_duplicate_unowned_and_oversized_teams(owned, ids):
    """Ogni esempio viola una regola: duplicati, proprietà o dimensione massima."""
    with pytest.raises(ValueError):
        rules.validate_team(ids, owned)


@pytest.mark.parametrize("ids", [None, "a", {}, [True], [1], [["a"]]],
                         ids=["nessuna-lista", "stringa", "oggetto", "booleano", "numero", "lista-annidata"])
def test_reject_non_array_and_non_string_ids(owned, ids):
    """Rifiuta tipi sbagliati, anche quando assomigliano a un identificativo."""
    with pytest.raises(ValueError):
        rules.validate_team(ids, owned)


@pytest.mark.parametrize("rarity, increase", [("comune", 5), ("raro", 3), ("epico", 1)])
def test_victory_reports_outcome_and_own_rarity_upgrade(rarity, increase):
    """Una differenza di 50 dà 50 XP e incrementi secondo la rarità del proprio mostro."""
    # Squadra 100 contro 50: differenza 50; 10%=5, 5%=2,5 -> 3, 2%=1.
    result = rules.resolve([monster("a", 100, rarity)], [monster("enemy", 50)])
    assert (result["player_score"], result["opponent_score"]) == (100, 50)
    assert result["outcome"] == "win"
    assert "xp_earned" not in result
    assert result["upgrades"] == [{"monster_id": "a", "amount": increase}]


def test_draw_reports_outcome_without_xp_or_upgrades():
    """Due mostri da 100 punti pareggiano: 25 XP e nessun potenziamento."""
    result = rules.resolve([monster("a")], [monster("enemy")])
    assert result["outcome"] == "draw"
    assert "xp_earned" not in result
    assert result["upgrades"] == []


def test_loss_reports_outcome_without_xp_or_upgrades():
    """Il mostro da 100 perde contro quello da 150: zero XP e nessun potenziamento."""
    result = rules.resolve([monster("a")], [monster("enemy", 150)])
    assert result["outcome"] == "loss"
    assert "xp_earned" not in result
    assert result["upgrades"] == []


@pytest.mark.parametrize("size", [1, 2, 3])
def test_opponents_are_equal_size_distinct_and_exclude_selected_team(size):
    """Verifica i vincoli degli avversari senza imporre una specifica estrazione."""
    items = [monster(identifier) for identifier in "abcdef"]
    result = rules.resolve(items[:size], items)
    opponents = [m["id"] for m in result["opponent_team"]]
    assert len(opponents) == size
    assert len(set(opponents)) == size
    assert set(opponents).isdisjoint({m["id"] for m in items[:size]})


def test_matchmaking_includes_the_25_percent_boundaries_and_excludes_outside(monkeypatch):
    """Per 100 punti, 75 e 125 sono ammessi; 74 e 126 sono fuori dalla fascia."""
    player = monster("player", 100)
    catalog = [player, monster("below", 74), monster("lower-bound", 75),
               monster("upper-bound", 125), monster("above", 126)]
    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in team) for team in teams}
        return teams[0]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    result = rules.resolve([player], catalog)

    assert observed["teams"] == {("lower-bound",), ("upper-bound",)}
    assert result["opponent_team"][0]["id"] in {"lower-bound", "upper-bound"}


def test_matchmaking_uses_total_team_score_for_two_vs_two(monkeypatch):
    """La soglia 25% è calcolata sul totale 2v2, non sui singoli mostri."""
    team = [monster("player-a", 100), monster("player-b", 100)]
    catalog = team + [monster("near-a", 80), monster("near-b", 80),
                      monster("far-a", 60), monster("far-b", 60)]
    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in candidate) for candidate in teams}
        return teams[0]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    result = rules.resolve(team, catalog)

    # 200 punti: soglia 50. Solo 80 + 80 (160, differenza 40) rientra;
    # le coppie 80 + 60 (140) e 60 + 60 (120) restano fuori.
    assert observed["teams"] == {("near-a", "near-b")}
    assert len(result["opponent_team"]) == 2
    assert result["opponent_score"] == 160


@pytest.mark.parametrize("size", [1, 2, 3], ids=["1v1", "2v2", "3v3"])
def test_matchmaking_25_percent_filter_applies_to_each_team_size(monkeypatch, size):
    """La stessa soglia sul totale filtra i candidati in 1v1, 2v2 e 3v3."""
    player_team = [monster(f"player-{index}", 100) for index in range(size)]
    candidate_values = ([75] * size + [100] * size + [125] * size
                        + [70] * size + [130] * size)
    candidates = [monster(f"candidate-{index}", value)
                  for index, value in enumerate(candidate_values)]
    player_total = sum(rules.score(item) for item in player_team)
    max_difference = max(1, rules.round_ratio(player_total * 25, 100))

    # Costruiamo l'insieme atteso dalle combinazioni e dai punteggi noti,
    # indipendentemente dalla scelta casuale effettiva del microservizio.
    expected = {
        tuple(item["id"] for item in team)
        for team in combinations(candidates, size)
        if abs(sum(rules.score(item) for item in team) - player_total) <= max_difference
    }
    all_teams = list(combinations(candidates, size))
    assert expected
    assert len(expected) < len(all_teams)  # La fixture contiene anche squadre fuori soglia.
    assert tuple(item["id"] for item in candidates[:size]) in expected  # Limite inferiore incluso.
    upper_start = size * 2
    assert tuple(item["id"] for item in candidates[upper_start:upper_start + size]) in expected
    assert tuple(item["id"] for item in candidates[size * 3:size * 4]) not in expected
    assert tuple(item["id"] for item in candidates[size * 4:size * 5]) not in expected

    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in team) for team in teams}
        return teams[0]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    result = rules.resolve(player_team, player_team + candidates)

    assert observed["teams"] == expected
    assert len(result["opponent_team"]) == size
    assert abs(result["player_score"] - result["opponent_score"]) <= max_difference


def test_matchmaking_rounds_the_25_percent_limit_half_up(monkeypatch):
    """Con 102 punti, 25% = 25,5 arrotonda a 26: le differenze 26 entrano."""
    player = monster("player", 102)
    catalog = [player, monster("lower-in", 76), monster("lower-out", 75),
               monster("upper-in", 128), monster("upper-out", 129)]
    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in team) for team in teams}
        return teams[0]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    rules.resolve([player], catalog)

    assert observed["teams"] == {("lower-in",), ("upper-in",)}


def test_matchmaking_falls_back_to_random_choice_among_closest_teams(monkeypatch):
    """Senza candidati entro il 25%, limita l'estrazione alle differenze minime."""
    player = monster("player", 100)
    catalog = [player, monster("far-low", 70), monster("closest-low", 74),
               monster("closest-high", 126), monster("far-high", 130)]
    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in team) for team in teams}
        return teams[-1]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    result = rules.resolve([player], catalog)

    assert observed["teams"] == {("closest-low",), ("closest-high",)}
    assert result["opponent_team"][0]["id"] == "closest-high"
    assert abs(result["player_score"] - result["opponent_score"]) == 26


def test_owned_but_unselected_monster_can_be_an_opponent():
    """Si escludono gli schierati: un mostro posseduto ma fuori squadra resta candidabile."""
    a, b = monster("a"), monster("b")
    result = rules.resolve([a], [a, b])
    assert result["opponent_team"][0]["id"] == "b"


def test_insufficient_catalog_is_rejected():
    """Se il catalogo contiene solo lo schierato, è atteso ValueError."""
    with pytest.raises(ValueError):
        rules.resolve([monster("a")], [monster("a")])


def test_resolution_does_not_mutate_catalog_or_owned_stats():
    """Il calcolo dell'esito lascia intatti i dati passati alla funzione."""
    team, items = [monster("a", 150)], [monster("enemy", 50)]
    # La copia profonda conserva anche le statistiche interne. Un secondo
    # riferimento allo stesso oggetto non permetterebbe di rilevare modifiche.
    before = copy.deepcopy((team, items))
    rules.resolve(team, items)
    assert (team, items) == before


def test_full_catalog_uses_70_25_5_weights(catalog, monkeypatch):
    """Verifica i pesi 70/25/5 controllando soltanto l'estrazione della rarità."""
    calls = {}

    def choose(rarities, *, weights, k):
        # Registriamo gli argomenti e scegliamo raro per rendere il test ripetibile.
        calls.update(rarities=list(rarities), weights=list(weights))
        return ["raro"]

    # monkeypatch è una fixture di pytest: ripristina choices a fine test,
    # anche se una delle verifiche fallisce. Il catalogo resta quello del test.
    monkeypatch.setattr(rules.RNG, "choices", choose)
    assert rules.choose_reward(catalog, set())["id"] == "b"
    assert calls["rarities"] == ["comune", "raro", "epico"]
    assert calls["weights"] == [70, 25, 5]


def test_exhausted_rarity_is_excluded_and_weights_are_renormalized(catalog, monkeypatch):
    """Esauriti i comuni, restano i pesi relativi 25 e 5 per raro ed epico."""
    calls = {}

    def choose(rarities, *, weights, k):
        calls.update(rarities=list(rarities), weights=list(weights))
        return ["epico"]

    # I pesi 25 e 5 diventano probabilità 25/30 e 5/30: non vanno riscritti.
    monkeypatch.setattr(rules.RNG, "choices", choose)
    assert rules.choose_reward(catalog, {"a"})["id"] == "c"
    assert calls["rarities"] == ["raro", "epico"]
    assert calls["weights"] == [25, 5]


def test_only_remaining_monster_is_selected(catalog):
    """Con un solo candidato non posseduto, il premio è necessariamente quello."""
    assert rules.choose_reward(catalog, {"a", "b"})["id"] == "c"


def test_complete_or_empty_catalog_assigns_nothing(catalog):
    """Senza candidati disponibili il risultato atteso è None."""
    assert rules.choose_reward(catalog, {"a", "b", "c"}) is None
    assert rules.choose_reward([], set()) is None


def test_mixed_team_uses_each_players_monster_rarity(monkeypatch):
    """Differenza di squadra 150: comune +15, raro +7,5 arrotondato a 8, epico +3."""
    team = [monster("a",100,"comune"), monster("b",100,"raro"), monster("c",100,"epico")]
    opponents = [monster("x",50),monster("y",50),monster("z",50)]
    # Il matchmaking ora sceglie una squadra completa da quelle ammissibili.
    monkeypatch.setattr(
        rules.RNG,
        "choice",
        lambda teams: next(team for team in teams
                           if {item["id"] for item in team} == {"x", "y", "z"}),
    )
    result = rules.resolve(team, team + opponents)
    assert (result["player_score"],result["opponent_score"]) == (300,150)
    assert result["upgrades"] == [{"monster_id":"a","amount":15},{"monster_id":"b","amount":8},{"monster_id":"c","amount":3}]


def test_no_reward_candidates_means_no_random_draw(catalog, monkeypatch):
    """Un catalogo esaurito deve terminare prima di chiedere una rarita casuale."""
    def forbidden(*args, **kwargs):
        pytest.fail("Non ci sono premi disponibili da estrarre")
    monkeypatch.setattr(rules.RNG, "choices", forbidden)
    assert rules.choose_reward(catalog, {"a","b","c"}) is None
