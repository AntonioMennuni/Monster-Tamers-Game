# Pytest tests for game rules; no server, network, Docker, or database is started.
# Each test_ function prepares data, calls a rule, and checks the result with assert.
# pytest.raises checks expected exceptions. parametrize runs a function for each
# listed combination and reports each result separately.
# Fixtures provide fresh data to every test to avoid shared mutations.
import copy
import importlib.util
from itertools import combinations
from pathlib import Path

import pytest

# Load only rules.py without starting Flask or importing the whole service.
# Resolve the path from this test file so execution does not depend on the shell directory.
MODULE_PATH = Path(__file__).resolve().parents[2] / "us14" / "rules.py"
spec = importlib.util.spec_from_file_location("game_rules", MODULE_PATH)
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


def monster(identifier, value=100, rarity="comune"):
    # Create a fake monster with every stat set to value unless a test changes it.
    return {"id": identifier, "name": identifier, "rarity": rarity,
            "stats": {key: value for key in ("forza", "salute", "velocita", "resistenza")}}


@pytest.fixture
def owned():
    # Provide a fresh collection to each test that requests the owned parameter.
    return [monster("a"), monster("b"), monster("c")]


@pytest.fixture
def catalog():
    # Provide one candidate per rarity so the selected reward is unambiguous.
    return [monster("a"), monster("b", 100, "raro"), monster("c", 100, "epico")]


def test_weighted_score_against_hand_calculation():
    # Compare the score with 152, calculated manually before running the test.
    item = monster("diavolo-di-manchester")
    item["stats"] = {"forza": 95, "salute": 170, "velocita": 70, "resistenza": 260}
    # Expected: (665 + 1020 + 210 + 1300) / 21 = 152.142857... -> 152.
    assert rules.score(item) == 152


# Pytest runs three independent cases, one for each rarity.
@pytest.mark.parametrize("rarity", ["comune", "raro", "epico"])
def test_rarity_does_not_multiply_score(rarity):
    # With identical stats, changing only rarity does not change the score.
    assert rules.score(monster("a", 100, rarity)) == 100


@pytest.mark.parametrize("numerator, denominator, expected", [
    (5, 2, 3), (49, 100, 0), (50, 100, 1), (51, 100, 1), (0, 100, 0),
])
def test_rounding_is_half_up_not_bankers_rounding(numerator, denominator, expected):
    # Check values below, at, and above the threshold; 0.5 rounds to 1 and 2.5 to 3.
    assert rules.round_ratio(numerator, denominator) == expected


def test_each_monster_is_rounded_before_team_sum():
    # Distinguish summing rounded scores from rounding the sum of contributions.
    a, b = monster("a", 0), monster("b", 0)
    a["stats"]["forza"] = 1  # Punteggio grezzo: 7/21 = 0,333...; arrotondato singolarmente diventa 0.
    b["stats"]["salute"] = 1  # Punteggio grezzo: 6/21 = 0,286...; arrotondato singolarmente diventa 0.
    # The rule sums individually rounded scores: 0 + 0 = 0.
    # Summing weighted contributions first and rounding once would make
    # (7 + 6)/21 = 0.619... become 1; this test distinguishes the two methods.
    result = rules.resolve([a, b], [monster("enemy-a", 1), monster("enemy-b", 1)])
    assert result["player_score"] == 0
    assert result["opponent_score"] == 2


@pytest.mark.parametrize("ids", [["a"], ["b", "a"], ["c", "b", "a"]], ids=["1v1", "2v2", "3v3"])
def test_valid_team_sizes_and_requested_order(owned, ids):
    # Teams of one, two, or three owned monsters preserve the selected order.
    assert [m["id"] for m in rules.validate_team(ids, owned)] == ids


def test_empty_draft_can_be_saved_but_not_fight(owned):
    # An empty draft can be saved but is rejected before an encounter starts.
    assert rules.validate_team([], owned, allow_empty=True) == []
    # The assertion passes only if this call raises ValueError.
    with pytest.raises(ValueError):
        rules.validate_team([], owned)


@pytest.mark.parametrize("ids", [["a", "a"], ["not-owned"], ["a", "b", "c", "d"]],
                         ids=["duplicati", "non-posseduto", "oltre-tre"])
def test_reject_duplicate_unowned_and_oversized_teams(owned, ids):
    # Each example violates a rule: duplicates, ownership, or the maximum team size.
    with pytest.raises(ValueError):
        rules.validate_team(ids, owned)


@pytest.mark.parametrize("ids", [None, "a", {}, [True], [1], [["a"]]],
                         ids=["nessuna-lista", "stringa", "oggetto", "booleano", "numero", "lista-annidata"])
def test_reject_non_array_and_non_string_ids(owned, ids):
    # Reject incorrect types, even when their values resemble an identifier.
    with pytest.raises(ValueError):
        rules.validate_team(ids, owned)


@pytest.mark.parametrize("rarity, increase", [("comune", 5), ("raro", 3), ("epico", 1)])
def test_victory_reports_outcome_and_own_rarity_upgrade(rarity, increase):
    # A score difference of 50 awards 50 XP and upgrades based on the player's monster rarity.
    # Team score 100 versus 50: difference 50; 10% = 5, 5% = 2.5 -> 3, 2% = 1.
    result = rules.resolve([monster("a", 100, rarity)], [monster("enemy", 50)])
    assert (result["player_score"], result["opponent_score"]) == (100, 50)
    assert result["outcome"] == "win"
    assert "xp_earned" not in result
    assert result["upgrades"] == [{"monster_id": "a", "amount": increase}]


def test_draw_reports_outcome_without_xp_or_upgrades():
    # Two monsters scoring 100 draw: award 25 XP and apply no upgrades.
    result = rules.resolve([monster("a")], [monster("enemy")])
    assert result["outcome"] == "draw"
    assert "xp_earned" not in result
    assert result["upgrades"] == []


def test_loss_reports_outcome_without_xp_or_upgrades():
    # A monster scoring 100 loses to one scoring 150: award no XP and apply no upgrades.
    result = rules.resolve([monster("a")], [monster("enemy", 150)])
    assert result["outcome"] == "loss"
    assert "xp_earned" not in result
    assert result["upgrades"] == []


@pytest.mark.parametrize("size", [1, 2, 3])
def test_opponents_are_equal_size_distinct_and_exclude_selected_team(size):
    # Check opponent constraints without requiring a particular random selection.
    items = [monster(identifier) for identifier in "abcdef"]
    result = rules.resolve(items[:size], items)
    opponents = [m["id"] for m in result["opponent_team"]]
    assert len(opponents) == size
    assert len(set(opponents)) == size
    assert set(opponents).isdisjoint({m["id"] for m in items[:size]})


def test_matchmaking_includes_the_25_percent_boundaries_and_excludes_outside(monkeypatch):
    # For a score of 100, 75 and 125 are allowed; 74 and 126 are outside the band.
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
    # The 25% threshold is based on the 2v2 team total, not individual monsters.
    team = [monster("player-a", 100), monster("player-b", 100)]
    catalog = team + [monster("near-a", 80), monster("near-b", 80),
                      monster("far-a", 60), monster("far-b", 60)]
    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in candidate) for candidate in teams}
        return teams[0]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    result = rules.resolve(team, catalog)

    # With 200 points, the 25% range is 50. Only 80 + 80 (160, difference 40) fits;
    # 80 + 60 (140) and 60 + 60 (120) are outside the range.
    assert observed["teams"] == {("near-a", "near-b")}
    assert len(result["opponent_team"]) == 2
    assert result["opponent_score"] == 160


@pytest.mark.parametrize("size", [1, 2, 3], ids=["1v1", "2v2", "3v3"])
def test_matchmaking_25_percent_filter_applies_to_each_team_size(monkeypatch, size):
    # The same team-total threshold filters candidates in 1v1, 2v2, and 3v3.
    player_team = [monster(f"player-{index}", 100) for index in range(size)]
    candidate_values = ([75] * size + [100] * size + [125] * size
                        + [70] * size + [130] * size)
    candidates = [monster(f"candidate-{index}", value)
                  for index, value in enumerate(candidate_values)]
    player_total = sum(rules.score(item) for item in player_team)
    max_difference = max(1, rules.round_ratio(player_total * 25, 100))

    # Derive the expected set from known combinations and scores, independently
    # of the microservice's actual random selection.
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
    # With 102 points, 25% = 25.5 rounds to 26, so a difference of 26 is allowed.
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
    # If no candidates are within 25%, restrict selection to the minimum differences.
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
    # Exclude deployed monsters; owned monsters outside the team remain eligible.
    a, b = monster("a"), monster("b")
    result = rules.resolve([a], [a, b])
    assert result["opponent_team"][0]["id"] == "b"


def test_insufficient_catalog_is_rejected():
    # Expect ValueError when the catalog contains only the deployed monster.
    with pytest.raises(ValueError):
        rules.resolve([monster("a")], [monster("a")])


def test_resolution_does_not_mutate_catalog_or_owned_stats():
    # Outcome calculation must leave the input data unchanged.
    team, items = [monster("a", 150)], [monster("enemy", 50)]
    # Deep-copy the nested statistics too; another reference to the same objects
    # would not reveal mutations.
    before = copy.deepcopy((team, items))
    rules.resolve(team, items)
    assert (team, items) == before


def test_full_catalog_uses_70_25_5_weights(catalog, monkeypatch):
    # Check the 70/25/5 weights by observing only the rarity selection.
    calls = {}

    def choose(rarities, *, weights, k):
        # Record the arguments and choose rare so the test is deterministic.
        calls.update(rarities=list(rarities), weights=list(weights))
        return ["raro"]

    # Pytest's monkeypatch fixture restores choices after the test, even if an
    # assertion fails. The catalog fixture remains unchanged.
    monkeypatch.setattr(rules.RNG, "choices", choose)
    assert rules.choose_reward(catalog, set())["id"] == "b"
    assert calls["rarities"] == ["comune", "raro", "epico"]
    assert calls["weights"] == [70, 25, 5]


def test_exhausted_rarity_is_excluded_and_weights_are_renormalized(catalog, monkeypatch):
    # Once common monsters are exhausted, the 25 and 5 weights remain for rare and epic.
    calls = {}

    def choose(rarities, *, weights, k):
        calls.update(rarities=list(rarities), weights=list(weights))
        return ["epico"]

    # Weights 25 and 5 become probabilities 25/30 and 5/30; they are not rewritten.
    monkeypatch.setattr(rules.RNG, "choices", choose)
    assert rules.choose_reward(catalog, {"a"})["id"] == "c"
    assert calls["rarities"] == ["raro", "epico"]
    assert calls["weights"] == [25, 5]


def test_only_remaining_monster_is_selected(catalog):
    # If only one unowned candidate exists, it must be selected as the reward.
    assert rules.choose_reward(catalog, {"a", "b"})["id"] == "c"


def test_complete_or_empty_catalog_assigns_nothing(catalog):
    # With no available candidates, the expected result is None.
    assert rules.choose_reward(catalog, {"a", "b", "c"}) is None
    assert rules.choose_reward([], set()) is None


def test_mixed_team_uses_each_players_monster_rarity(monkeypatch):
    # For a team difference of 150: common +15, rare +7.5 rounded to 8, epic +3.
    team = [monster("a",100,"comune"), monster("b",100,"raro"), monster("c",100,"epico")]
    opponents = [monster("x",50),monster("y",50),monster("z",50)]
    # Matchmaking selects a complete team from the eligible opponent teams.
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
    # An exhausted catalog must stop before requesting a random rarity.
    def forbidden(*args, **kwargs):
        pytest.fail("Non ci sono premi disponibili da estrarre")
    monkeypatch.setattr(rules.RNG, "choices", forbidden)
    assert rules.choose_reward(catalog, {"a","b","c"}) is None
