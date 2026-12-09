# Pytest coverage for game rules without a server, network, Docker, or database.
# Each test_ function prepares data, calls a rule, and checks the result with
# assert. pytest.raises checks expected exceptions. parametrize repeats a
# function for each listed combination and reports a result for each one.
# Fixtures return fresh data for each test to avoid shared modifications.
import copy
import importlib.util
from itertools import combinations
from pathlib import Path

import pytest

# Load only rules.py, without starting Flask or importing the entire service.
# The path is relative to this file, so it does not depend on the terminal directory.
MODULE_PATH = Path(__file__).resolve().parents[2] / "us14" / "rules.py"
spec = importlib.util.spec_from_file_location("game_rules", MODULE_PATH)
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


def monster(identifier, value=100, rarity="comune"):
    # Create a mock monster with all stats set to value unless the test overrides them.
    return {"id": identifier, "name": identifier, "rarity": rarity,
            "stats": {key: value for key in ("forza", "salute", "velocita", "resistenza")}}


@pytest.fixture
def owned():
    # Create a fresh collection for each test that needs the owned parameter.
    return [monster("a"), monster("b"), monster("c")]


@pytest.fixture
def catalog():
    # Provide one candidate per rarity so the selected reward is unambiguous.
    return [monster("a"), monster("b", 100, "raro"), monster("c", 100, "epico")]


def test_weighted_score_against_hand_calculation():
    # Compare the score with 152, calculated manually before running the test.
    item = monster("braciacoda")
    item["stats"] = {"forza": 95, "salute": 170, "velocita": 70, "resistenza": 260}
    # Attesa: (665 + 1020 + 210 + 1300) / 21 = 152,142857... -> 152.
    assert rules.score(item) == 152


# pytest runs three separate cases, one for each rarity value.
@pytest.mark.parametrize("rarity", ["comune", "raro", "epico"])
def test_rarity_does_not_multiply_score(rarity):
    # With identical stats, changing only rarity leaves the score unchanged.
    assert rules.score(monster("a", 100, rarity)) == 100


@pytest.mark.parametrize("numerator, denominator, expected", [
    (5, 2, 3), (49, 100, 0), (50, 100, 1), (51, 100, 1), (0, 100, 0),
])
def test_rounding_is_half_up_not_bankers_rounding(numerator, denominator, expected):
    # Check values below, at, and above the threshold; 0.5 becomes 1 and 2.5 becomes 3.
    assert rules.round_ratio(numerator, denominator) == expected


def test_each_monster_is_rounded_before_team_sum():
    # Distinguish summing rounded scores from rounding the sum.
    a, b = monster("a", 0), monster("b", 0)
    a["stats"]["forza"] = 1  # Punteggio grezzo: 7/21 = 0,333...; arrotondato singolarmente diventa 0.
    b["stats"]["salute"] = 1  # Punteggio grezzo: 6/21 = 0,286...; arrotondato singolarmente diventa 0.
    # The rule sums the individually rounded scores: 0 + 0 = 0.
    # If contributions were summed first and rounded only at the end,
    # (7 + 6)/21 = 0.619... would become 1; the test distinguishes the methods.
    result = rules.resolve([a, b], [monster("enemy-a", 1), monster("enemy-b", 1)])
    assert result["player_score"] == 0
    assert result["opponent_score"] == 2


@pytest.mark.parametrize("ids", [["a"], ["b", "a"], ["c", "b", "a"]], ids=["1v1", "2v2", "3v3"])
def test_valid_team_sizes_and_requested_order(owned, ids):
    # Teams of one, two, or three owned monsters preserve the selected order.
    assert [m["id"] for m in rules.validate_team(ids, owned)] == ids


def test_empty_draft_can_be_saved_but_not_fight(owned):
    # An empty draft can be saved but is rejected before an encounter.
    assert rules.validate_team([], owned, allow_empty=True) == []
    # The block passes only if this call raises ValueError.
    with pytest.raises(ValueError):
        rules.validate_team([], owned)


@pytest.mark.parametrize("ids", [["a", "a"], ["not-owned"], ["a", "b", "c", "d"]],
                         ids=["duplicati", "non-posseduto", "oltre-tre"])
def test_reject_duplicate_unowned_and_oversized_teams(owned, ids):
    # Each example violates a rule: duplicates, ownership, or maximum size.
    with pytest.raises(ValueError):
        rules.validate_team(ids, owned)


@pytest.mark.parametrize("ids", [None, "a", {}, [True], [1], [["a"]]],
                         ids=["nessuna-lista", "stringa", "oggetto", "booleano", "numero", "lista-annidata"])
def test_reject_non_array_and_non_string_ids(owned, ids):
    # Reject invalid types, even when they resemble an identifier.
    with pytest.raises(ValueError):
        rules.validate_team(ids, owned)


@pytest.mark.parametrize("rarity, increase", [("comune", 5), ("raro", 3), ("epico", 1)])
def test_victory_reports_outcome_and_own_rarity_upgrade(rarity, increase):
    # A 50-point difference awards 50 XP and upgrades based on the owned monster's rarity.
    # Squadra 100 contro 50: differenza 50; 10%=5, 5%=2,5 -> 3, 2%=1.
    result = rules.resolve([monster("a", 100, rarity)], [monster("enemy", 50)])
    assert (result["player_score"], result["opponent_score"]) == (100, 50)
    assert result["outcome"] == "win"
    assert "xp_earned" not in result
    assert result["upgrades"] == [{"monster_id": "a", "amount": increase}]


def test_draw_reports_outcome_without_xp_or_upgrades():
    # Two 100-point monsters draw: 25 XP and no upgrades.
    result = rules.resolve([monster("a")], [monster("enemy")])
    assert result["outcome"] == "draw"
    assert "xp_earned" not in result
    assert result["upgrades"] == []


def test_loss_reports_outcome_without_xp_or_upgrades():
    # A 100-point monster loses to a 150-point monster: zero XP and no upgrades.
    result = rules.resolve([monster("a")], [monster("enemy", 150)])
    assert result["outcome"] == "loss"
    assert "xp_earned" not in result
    assert result["upgrades"] == []


@pytest.mark.parametrize("size", [1, 2, 3])
def test_opponents_are_equal_size_distinct_and_exclude_selected_team(size):
    # Check opponent constraints without requiring a specific random draw.
    items = [monster(identifier) for identifier in "abcdef"]
    result = rules.resolve(items[:size], items)
    opponents = [m["id"] for m in result["opponent_team"]]
    assert len(opponents) == size
    assert len(set(opponents)) == size
    assert set(opponents).isdisjoint({m["id"] for m in items[:size]})


def test_matchmaking_includes_the_25_percent_boundaries_and_excludes_outside(monkeypatch):
    # For 100 points, 75 and 125 are allowed; 74 and 126 are outside the range.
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
    # The 25% threshold is calculated on the 2v2 total, not on individual monsters.
    team = [monster("player-a", 100), monster("player-b", 100)]
    catalog = team + [monster("near-a", 80), monster("near-b", 80),
                      monster("far-a", 60), monster("far-b", 60)]
    observed = {}

    def choose(teams):
        observed["teams"] = {tuple(item["id"] for item in candidate) for candidate in teams}
        return teams[0]

    monkeypatch.setattr(rules.RNG, "choice", choose)
    result = rules.resolve(team, catalog)

    # 200 points: threshold 50. Only 80 + 80 (160, difference 40) is within range;
    # the pairs 80 + 60 (140) and 60 + 60 (120) remain outside it.
    assert observed["teams"] == {("near-a", "near-b")}
    assert len(result["opponent_team"]) == 2
    assert result["opponent_score"] == 160


@pytest.mark.parametrize("size", [1, 2, 3], ids=["1v1", "2v2", "3v3"])
def test_matchmaking_25_percent_filter_applies_to_each_team_size(monkeypatch, size):
    # The same total-score threshold filters candidates in 1v1, 2v2, and 3v3.
    player_team = [monster(f"player-{index}", 100) for index in range(size)]
    candidate_values = ([75] * size + [100] * size + [125] * size
                        + [70] * size + [130] * size)
    candidates = [monster(f"candidate-{index}", value)
                  for index, value in enumerate(candidate_values)]
    player_total = sum(rules.score(item) for item in player_team)
    max_difference = max(1, rules.round_ratio(player_total * 25, 100))

    # Build the expected set from the known combinations and scores,
    # independently of the microservice's actual random choice.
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
    # With 102 points, 25% = 25.5 rounds to 26, so a difference of 26 is included.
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
    # If no candidates are within 25%, limit the draw to the smallest differences.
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
    # Exclude selected monsters; an owned monster outside the team remains eligible.
    a, b = monster("a"), monster("b")
    result = rules.resolve([a], [a, b])
    assert result["opponent_team"][0]["id"] == "b"


def test_insufficient_catalog_is_rejected():
    # Expect ValueError if the catalog contains only the selected monster.
    with pytest.raises(ValueError):
        rules.resolve([monster("a")], [monster("a")])


def test_resolution_does_not_mutate_catalog_or_owned_stats():
    # Outcome calculation leaves the input data unchanged.
    team, items = [monster("a", 150)], [monster("enemy", 50)]
    # A deep copy also preserves the internal stats. A second reference to the
    # same object would not let us detect changes.
    before = copy.deepcopy((team, items))
    rules.resolve(team, items)
    assert (team, items) == before


def test_full_catalog_uses_70_25_5_weights(catalog, monkeypatch):
    # Check the 70/25/5 weights by inspecting only the rarity draw.
    calls = {}

    def choose(rarities, *, weights, k):
        # Record the arguments and choose rare to make the test repeatable.
        calls.update(rarities=list(rarities), weights=list(weights))
        return ["raro"]

    # monkeypatch is a pytest fixture: it restores choices at the end of the test,
    # even if an assertion fails. The catalog remains the one defined by the test.
    monkeypatch.setattr(rules.RNG, "choices", choose)
    assert rules.choose_reward(catalog, set())["id"] == "b"
    assert calls["rarities"] == ["comune", "raro", "epico"]
    assert calls["weights"] == [70, 25, 5]


def test_exhausted_rarity_is_excluded_and_weights_are_renormalized(catalog, monkeypatch):
    # Once common monsters are exhausted, the relative weights 25 and 5 remain for rare and epic.
    calls = {}

    def choose(rarities, *, weights, k):
        calls.update(rarities=list(rarities), weights=list(weights))
        return ["epico"]

    # Weights 25 and 5 become probabilities 25/30 and 5/30; they must not be rewritten.
    monkeypatch.setattr(rules.RNG, "choices", choose)
    assert rules.choose_reward(catalog, {"a"})["id"] == "c"
    assert calls["rarities"] == ["raro", "epico"]
    assert calls["weights"] == [25, 5]


def test_only_remaining_monster_is_selected(catalog):
    # If there is only one unowned candidate, it must be selected as the reward.
    assert rules.choose_reward(catalog, {"a", "b"})["id"] == "c"


def test_complete_or_empty_catalog_assigns_nothing(catalog):
    # Expect None when no candidates are available.
    assert rules.choose_reward(catalog, {"a", "b", "c"}) is None
    assert rules.choose_reward([], set()) is None


def test_mixed_team_uses_each_players_monster_rarity(monkeypatch):
    # For a team difference of 150: common +15, rare +7.5 rounded to 8, epic +3.
    team = [monster("a",100,"comune"), monster("b",100,"raro"), monster("c",100,"epico")]
    opponents = [monster("x",50),monster("y",50),monster("z",50)]
    # Matchmaking now chooses a complete team from the eligible teams.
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
    # An exhausted catalog must return before requesting a random rarity.
    def forbidden(*args, **kwargs):
        pytest.fail("There are no rewards available to draw")
    monkeypatch.setattr(rules.RNG, "choices", forbidden)
    assert rules.choose_reward(catalog, {"a","b","c"}) is None
