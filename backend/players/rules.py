# Player validation and XP progression rules, kept independent of HTTP and database adapters.
import re

ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
XP = {"win": 50, "draw": 25, "loss": 0}
THRESHOLD = 150


class Problem(Exception):
    # Expected domain rejection translated to an HTTP error by the service adapter.
    def __init__(self, code, message, status=400):
        self.code, self.message, self.status = code, message, status


def validate_profile(player_id, name):
    # Validate the player ID and display name without modifying either value.
    if not isinstance(player_id, str) or not ID.fullmatch(player_id):
        raise Problem("invalid_player_id", "Invalid player ID")
    if not isinstance(name, str) or not name.strip() or len(name) > 80 or not name.isprintable():
        raise Problem("invalid_name", "Display name must be printable and between 1 and 80 characters")


def xp_for_outcome(outcome):
    # Players is the single authority for converting encounter outcomes into XP.
    if not isinstance(outcome, str) or outcome not in XP:
        raise Problem("invalid_outcome", "Outcome must be win, draw or loss")
    return XP[outcome]


def validate_event(encounter_id, outcome):
    # Reject malformed events before the service opens a database transaction.
    if not isinstance(encounter_id, str) or not ID.fullmatch(encounter_id):
        raise Problem("invalid_encounter_id", "Invalid encounter ID")
    xp_for_outcome(outcome)


def next_reward_at(total):
    # Return the first reward threshold above the current cumulative XP total.
    return (total // THRESHOLD + 1) * THRESHOLD


def crossed_thresholds(before, after):
    # Return every threshold crossed; for example, 125 -> 175 returns [150].
    return [step * THRESHOLD for step in range(before // THRESHOLD + 1, after // THRESHOLD + 1)]


def credit_result(current, previous, outcome):
    # Calculate earned XP, total, thresholds, and replay status without writing data.
    # The service performs receipt lookup and persistence in its transaction.
    # A replay returns the receipt's historical total even if later encounters
    # have already advanced the current profile.
    earned = xp_for_outcome(outcome)
    if previous:
        if previous["outcome"] != outcome or previous["xp_earned"] != earned:
            raise Problem("event_conflict", "This encounter has already been recorded with different data", 409)
        total = previous["xp_after"]
        before = total - earned
    else:
        before, total = current, current + earned
    return total, crossed_thresholds(before, total), bool(previous)
