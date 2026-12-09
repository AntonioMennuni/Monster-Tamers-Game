# Password rules enforce length and reject predictable choices without composition requirements.
from pathlib import Path

MIN_LENGTH = 15
MAX_LENGTH = 128


def _comparison_key(value):
    # Normalize only for blocklist comparisons; preserve the password exactly as entered.
    return "".join(value.casefold().split())


# The blocklist ships in the image; no password is sent to a third party.
# Auth fails to start if the required policy data file is missing.
_BLOCKLIST = frozenset(
    _comparison_key(line)
    for line in Path(__file__).with_name("common-passwords.txt").read_text(encoding="utf-8").splitlines()
    if line.strip()
) | frozenset({
    "monstertamers", "monstertamer", "monstertamers123", "monstertamers123!",
    "password123456789", "password123456789!", "123456789012345", "12345678901234567890",
    "qwertyuiopasdfgh", "qwertyuiopasdfghjkl", "iloveyouforever", "questaelamiapassword",
})


def password_policy_error(password, username=""):
    # Return a user-facing validation message, or None when the password is acceptable.
    if not isinstance(password, str) or not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return "Usa una password da 15 a 128 caratteri."
    if not password.isprintable():
        return "Usa caratteri stampabili: gli spazi sono ammessi, tab e ritorni a capo no."
    key = _comparison_key(password)
    if not key or key in _BLOCKLIST or (username and key == _comparison_key(username)):
        return "Questa password e troppo comune o prevedibile. Scegli una frase piu originale."
    # Reject patterns such as one repeated character or a duplicated common word.
    # Check the whole password so a common word inside a longer passphrase remains allowed.
    if any(len(key) % size == 0 and key == key[:size] * (len(key) // size)
           for size in range(1, min(8, len(key) // 2) + 1)):
        return "Evita una password composta soltanto dalla stessa breve sequenza ripetuta."
    return None
