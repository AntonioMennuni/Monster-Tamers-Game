# Passwords use a random salt and scrypt; comparison does not reveal matching prefixes.
import hashlib
import hmac
import secrets

N, R, P = 2**14, 8, 1


def _derive(password, salt):
    # Use fixed parameters: scrypt's cost slows password guessing attempts.
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P,
                          dklen=32, maxmem=64 * 1024 * 1024)


def hash_password(password):
    # Store the algorithm, parameters, salt, and derived key; never the original password.
    salt = secrets.token_bytes(16)
    return f"scrypt${N}${R}${P}${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password, stored):
    # Check the format and compare derived keys with compare_digest.
    try:
        algorithm, n, r, p, salt, digest = stored.split("$")
        # Reject arbitrary parameters that could make the server consume excessive memory.
        if (algorithm, int(n), int(r), int(p)) != ("scrypt", N, R, P):
            return False
        raw_salt, expected = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(raw_salt) != 16 or len(expected) != 32:
            return False
        return hmac.compare_digest(_derive(password, raw_salt), expected)
    except (ValueError, TypeError, AttributeError):
        return False


# Even a nonexistent user requires an scrypt calculation and gets the same response.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))
