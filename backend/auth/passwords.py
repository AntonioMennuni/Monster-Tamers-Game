"""Password con salt casuale e scrypt; il confronto non rivela prefissi corretti."""
import hashlib
import hmac
import secrets

N, R, P = 2**14, 8, 1


def _derive(password, salt):
    "Usa parametri fissi: il costo scrypt rallenta i tentativi sulle password."
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P,
                          dklen=32, maxmem=64 * 1024 * 1024)


def hash_password(password):
    "Salva algoritmo, parametri, salt e derivato; mai la password originale."
    salt = secrets.token_bytes(16)
    return f"scrypt${N}${R}${P}${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password, stored):
    "Controlla il formato e confronta i derivati con compare_digest."
    try:
        algorithm, n, r, p, salt, digest = stored.split("$")
        # Non accettiamo parametri arbitrari che farebbero consumare memoria al server.
        if (algorithm, int(n), int(r), int(p)) != ("scrypt", N, R, P):
            return False
        raw_salt, expected = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(raw_salt) != 16 or len(expected) != 32:
            return False
        return hmac.compare_digest(_derive(password, raw_salt), expected)
    except (ValueError, TypeError, AttributeError):
        return False


# Anche un utente inesistente richiede un calcolo scrypt, con la stessa risposta.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))
