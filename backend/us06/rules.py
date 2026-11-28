"""Regole di Collezione: inizializzazione, validazioni, ricevute e massimali."""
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
    """Identificativo del giocatore: da 1 a 80 lettere ASCII, numeri, _ o -."""
    return isinstance(value, str) and bool(PLAYER_ID_PATTERN.fullmatch(value))


def valid_operation_id(value):
    """Le operazioni ammettono anche : per comporre ID stabili a partire dall'incontro."""
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9:_-]{1,180}", value))


def valid_monster_id(value):
    """ID del catalogo: lettere minuscole, numeri e trattini, fino a 100 caratteri."""
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z0-9-]{1,100}", value))


def valid_amount(value):
    """Un incremento e un intero tra zero e un milione; i booleani sono rifiutati."""
    return type(value) is int and 0 <= value <= 1_000_000


def fingerprint(kind, body):
    """Stessa operazione e stessi dati producono la stessa impronta, indipendentemente dall'ordine delle chiavi."""
    return hashlib.sha256(json.dumps([kind, body], sort_keys=True).encode()).hexdigest()


def upgraded_stats(monster, amount):
    """Calcola nuovi valori e stato maxed senza modificare il mostro ricevuto."""
    caps = CAPS[monster["rarity"]]
    updated = {key: min(cap, monster[key] + amount) for key, cap in caps.items()}
    return updated, all(updated[key] == cap for key, cap in caps.items())


def select_starters(items, count):
    """Sceglie comuni senza ripetizioni; segnala cataloghi non utilizzabili."""
    if not isinstance(items, list):
        raise ValueError("US-10 returned an invalid catalog")
    commons = [monster for monster in items if monster.get("rarity") == "comune"]
    if len(commons) < count:
        raise ValueError("Catalog contains too few common monsters")
    return random.SystemRandom().sample(commons, count)
