# Pure game rules. All scores and decisions are computed by US-14.
from itertools import combinations
import random

WEIGHTS = {"forza": 7, "salute": 6, "velocita": 3, "resistenza": 5}
# Rarer monsters receive smaller upgrades; reward weights apply only to available rarities.
UPGRADE_PERCENT = {"comune": 10, "raro": 5, "epico": 2}
REWARD_WEIGHTS = {"comune": 70, "raro": 25, "epico": 5}
MAX_OPPONENT_SCORE_DIFFERENCE_PERCENT = 25
RNG = random.SystemRandom()


def round_ratio(numerator, denominator):
    # Exact non-negative integer arithmetic, including half-up ties.
    return (2 * numerator + denominator) // (2 * denominator)


def score(monster):
    # Divide by the sum of weights so the weighted score stays on the stats' scale.
    return round_ratio(sum(monster["stats"][k] * w for k, w in WEIGHTS.items()), 21)


def validate_team(ids, collection, allow_empty=False):
    if not isinstance(ids, list) or not (0 if allow_empty else 1) <= len(ids) <= 3:
        raise ValueError("Select between 1 and 3 monsters (an empty draft is allowed when saving)")
    if any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Team must contain distinct monster IDs")
    # Resolve IDs from the player's collection to prevent using unowned monsters.
    owned = {m["id"]: m for m in collection}
    if any(i not in owned for i in ids):
        raise ValueError("Team may contain only monsters owned by this player")
    return [owned[i] for i in ids]


def resolve(team, catalog):
    # The player's monsters cannot also appear on the opponent's side.
    selected = {m["id"] for m in team}
    candidates = [m for m in catalog if m["id"] not in selected]
    if len(candidates) < len(team):
        raise ValueError("Catalog contains too few distinct opponents")

    player_scores = [score(m) for m in team]
    player_total = sum(player_scores)
    possible_teams = [
        (sum(score(monster) for monster in opponent_team), opponent_team)
        for opponent_team in combinations(candidates, len(team))
    ]
    if not possible_teams:
        raise ValueError("Catalog contains too few distinct opponents")

    max_difference = max(
        1,
        round_ratio(player_total * MAX_OPPONENT_SCORE_DIFFERENCE_PERCENT, 100),
    )
    balanced_teams = [
        opponent_team
        for opponent_total, opponent_team in possible_teams
        if abs(player_total - opponent_total) <= max_difference
    ]

    # If the catalog has no team inside the target range, use its closest score.
    if not balanced_teams:
        # Keep matchmaking possible when no opponent falls within the preferred margin.
        closest_difference = min(abs(player_total - opponent_total)
                                 for opponent_total, _ in possible_teams)
        balanced_teams = [
            opponent_team
            for opponent_total, opponent_team in possible_teams
            if abs(player_total - opponent_total) == closest_difference
        ]

    # Randomize among equally suitable teams instead of always favoring catalog order.
    opponents = list(RNG.choice(balanced_teams))
    opponent_scores = [score(m) for m in opponents]
    difference = player_total - sum(opponent_scores)
    outcome = "win" if difference > 0 else "draw" if difference == 0 else "loss"
    return {
        "player_team": [dict(m, score=s) for m, s in zip(team, player_scores)],
        "opponent_team": [dict(m, score=s) for m, s in zip(opponents, opponent_scores)],
        "player_score": sum(player_scores), "opponent_score": sum(opponent_scores),
        "outcome": outcome,
        # Only wins grant upgrades; rarity determines the percentage of the score gap.
        "upgrades": [
            {"monster_id": m["id"], "amount": round_ratio(difference * UPGRADE_PERCENT[m["rarity"]], 100)}
            for m in team
        ] if difference > 0 else [],
    }


def choose_reward(catalog, owned_ids):
    # Exclude owned monsters before drawing, and return no reward when the catalog is exhausted.
    available = [m for m in catalog if m["id"] not in owned_ids]
    rarities = [r for r in REWARD_WEIGHTS if any(m["rarity"] == r for m in available)]
    if not rarities:
        return None
    # Renormalize weights over rarities that still have at least one available monster.
    rarity = RNG.choices(rarities, weights=[REWARD_WEIGHTS[r] for r in rarities], k=1)[0]
    return RNG.choice([m for m in available if m["rarity"] == rarity])
