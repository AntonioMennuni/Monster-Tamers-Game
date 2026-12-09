# Password rules: length and predictable choices, without composition requirements.
from pathlib import Path

MIN_LENGTH = 15
MAX_LENGTH = 128


def _comparison_key(value):
    # Normalize only for blocklist lookup; do not modify the stored password.
    return "".join(value.casefold().split())


# The list is bundled in the image: no passwords are sent to third parties.
# If the file is missing, Auth will not start without the required check.
_BLOCKLIST = frozenset(
    _comparison_key(line)
    for line in Path(__file__).with_name("common-passwords.txt").read_text(encoding="utf-8").splitlines()
    if line.strip()
) | frozenset({
    "monstertamers", "monstertamer", "monstertamers123", "monstertamers123!",
    "password123456789", "password123456789!", "123456789012345", "12345678901234567890",
    "qwertyuiopasdfgh", "qwertyuiopasdfghjkl", "iloveyouforever", "thisismypassword",
})


def password_policy_error(password, username=""):
    # Return an explanation for registration, or None if the password is valid.
    if not isinstance(password, str) or not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return "Use a password between 15 and 128 characters long."
    if not password.isprintable():
        return "Use printable characters: spaces are allowed, but tabs and line breaks are not."
    key = _comparison_key(password)
    if not key or key in _BLOCKLIST or (username and key == _comparison_key(username)):
        return "This password is too common or predictable. Choose a more original passphrase."
    # Block choices such as a single repeated letter or passwordpassword.
    # The entire password is evaluated, so a normal word within a passphrase is still allowed.
    if any(len(key) % size == 0 and key == key[:size] * (len(key) // size)
           for size in range(1, min(8, len(key) // 2) + 1)):
        return "Avoid a password made up entirely of the same short sequence repeated."
    return None
