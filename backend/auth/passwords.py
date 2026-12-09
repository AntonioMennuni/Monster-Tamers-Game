# Password hashing with a random salt and scrypt; comparisons do not reveal matching prefixes.
import hashlib
import hmac
import secrets

N, R, P = 2**14, 8, 1


def _derive(password, salt):
    # Use fixed scrypt parameters to make offline password guessing more expensive.
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P,
                          dklen=32, maxmem=64 * 1024 * 1024)


def hash_password(password):
    # Store the algorithm, parameters, salt, and derived key, never the original password.
    salt = secrets.token_bytes(16)
    return f"scrypt${N}${R}${P}${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password, stored):
    # Validate the stored format and compare derived keys with a constant-time operation.
    try:
        algorithm, n, r, p, salt, digest = stored.split("$")
        # Reject arbitrary parameters that could force excessive server memory consumption.
        if (algorithm, int(n), int(r), int(p)) != ("scrypt", N, R, P):
            return False
        raw_salt, expected = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(raw_salt) != 16 or len(expected) != 32:
            return False
        return hmac.compare_digest(_derive(password, raw_salt), expected)
    except (ValueError, TypeError, AttributeError):
        return False


# Perform a scrypt calculation even for unknown users, keeping login work and responses consistent.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))
