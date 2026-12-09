# Collection rules for initialization, validation, receipts, and stat caps.
import hashlib
import json
import random
import re

PLAYER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
CAPS = {
    "comune": {"forza": 200, "salute": 300, "velocita": 150, "resistenza": 500},
    "raro": {"forza": 400, "salute": 500, "velocita": 320, "resistenza": 750},
    "epico": {"forza": 600, "salute": 750, "velocita": 500, "resistenza": 1000},
}


def valid_player_id(value):
    # Player IDs allow 1-80 ASCII letters, digits, underscores, or hyphens.
    return isinstance(value, str) and bool(PLAYER_ID_PATTERN.fullmatch(value))


def valid_operation_id(value):
    # Colons allow stable operation IDs to be composed from encounter identifiers.
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9:_-]{1,180}", value))


def valid_monster_id(value):
    # Catalog IDs allow lowercase letters, digits, and hyphens, up to 100 characters.
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z0-9-]{1,100}", value))


def valid_amount(value):
    # Require an integer from zero to one million; Python booleans are rejected.
    return type(value) is int and 0 <= value <= 1_000_000


def fingerprint(kind, body):
    # Sorting JSON keys makes the fingerprint stable regardless of field order.
    return hashlib.sha256(json.dumps([kind, body], sort_keys=True).encode()).hexdigest()


def upgraded_stats(monster, amount):
    # Return capped stats and their maxed state without mutating the input monster.
    caps = CAPS[monster["rarity"]]
    updated = {key: min(cap, monster[key] + amount) for key, cap in caps.items()}
    return updated, all(updated[key] == cap for key, cap in caps.items())


def select_starters(items, count):
    # Select distinct common monsters and reject catalogs that cannot fill the starter set.
    if not isinstance(items, list):
        raise ValueError("US-10 returned an invalid catalog")
    commons = [monster for monster in items if monster.get("rarity") == "comune"]
    if len(commons) < count:
        raise ValueError("Catalog contains too few common monsters")
    return random.SystemRandom().sample(commons, count)
