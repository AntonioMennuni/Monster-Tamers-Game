"""Validazioni e progressione XP di Giocatori, separate da HTTP e database."""
import re

ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
XP = {"win": 50, "draw": 25, "loss": 0}
THRESHOLD = 150


class Problem(Exception):
    """Rifiuto previsto: il servizio HTTP traduce codice, messaggio e stato."""
    def __init__(self, code, message, status=400):
        self.code, self.message, self.status = code, message, status


def validate_profile(player_id, name):
    """Controlla il formato dell'ID e il nome visualizzato, senza modificare i dati."""
    if not isinstance(player_id, str) or not ID.fullmatch(player_id):
        raise Problem("invalid_player_id", "Invalid player ID")
    if not isinstance(name, str) or not name.strip() or len(name) > 80 or not name.isprintable():
        raise Problem("invalid_name", "Display name must be printable and between 1 and 80 characters")


def validate_xp(outcome, earned):
    """Gli XP devono essere l'intero previsto dall'esito; bool non vale come int."""
    if not isinstance(outcome, str) or outcome not in XP or type(earned) is not int or earned != XP[outcome]:
        raise Problem("invalid_xp", "XP must match the encounter outcome: win=50, draw=25, loss=0")


def validate_event(encounter_id, outcome, earned):
    """Rifiuta un evento non valido prima che il servizio apra la transazione."""
    if not isinstance(encounter_id, str) or not ID.fullmatch(encounter_id):
        raise Problem("invalid_encounter_id", "Invalid encounter ID")
    validate_xp(outcome, earned)


def next_reward_at(total):
    """Restituisce la prima soglia successiva al totale cumulativo corrente."""
    return (total // THRESHOLD + 1) * THRESHOLD


def crossed_thresholds(before, after):
    """Le soglie appena attraversate: 125 -> 175 produce [150], non una lista vuota."""
    return [step * THRESHOLD for step in range(before // THRESHOLD + 1, after // THRESHOLD + 1)]


def credit_result(current, previous, outcome, earned):
    """Calcola totale, soglie e indicazione di ripetizione, senza scrivere dati.

    La ricerca e il salvataggio dell'evento restano nella transazione del servizio.
    Una ripetizione usa il totale storico della ricevuta, anche se il profilo
    corrente e gia avanzato grazie ad altri incontri.
    """
    validate_xp(outcome, earned)
    if previous:
        if previous["outcome"] != outcome or previous["xp_earned"] != earned:
            raise Problem("event_conflict", "This encounter has already been recorded with different data", 409)
        total = previous["xp_after"]
        before = total - earned
    else:
        before, total = current, current + earned
    return total, crossed_thresholds(before, total), bool(previous)
