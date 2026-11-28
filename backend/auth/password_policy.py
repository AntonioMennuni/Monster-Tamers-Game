"""Regole della password: lunghezza e scelte prevedibili, senza obblighi di composizione."""
from pathlib import Path

MIN_LENGTH = 15
MAX_LENGTH = 128


def _comparison_key(value):
    """Normalizza solo la ricerca nella blocklist; non modifica la password salvata."""
    return "".join(value.casefold().split())


# La lista e inclusa nell'immagine: nessuna password viene inviata a terzi.
# Se manca il file, Auth non parte senza il controllo previsto.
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
    """Restituisce una spiegazione per la registrazione, oppure None se valida."""
    if not isinstance(password, str) or not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return "Usa una password da 15 a 128 caratteri."
    if not password.isprintable():
        return "Usa caratteri stampabili: gli spazi sono ammessi, tab e ritorni a capo no."
    key = _comparison_key(password)
    if not key or key in _BLOCKLIST or (username and key == _comparison_key(username)):
        return "Questa password e troppo comune o prevedibile. Scegli una frase piu originale."
    # Blocca scelte come una sola lettera ripetuta o passwordpassword.
    # Si valuta l'intera password: una normale parola dentro una frase resta ammessa.
    if any(len(key) % size == 0 and key == key[:size] * (len(key) // size)
           for size in range(1, min(8, len(key) // 2) + 1)):
        return "Evita una password composta soltanto dalla stessa breve sequenza ripetuta."
    return None
