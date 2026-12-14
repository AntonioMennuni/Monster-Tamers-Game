# Password policy

Auth enforces the same policy during registration, login and CLI operations.
Passwords must contain 15–128 printable characters. Spaces are allowed.
Uppercase letters, digits and symbols are optional. Auth preserves the full
password exactly as entered and keeps it out of logs.

The server rejects entries in the local SecLists blocklist, predictable
game-related choices, passwords identical to the username and passwords made
entirely of a repeating short sequence. Only the blocklist comparison ignores
case and spaces. Hashing uses the original password. The check runs locally
without external services. Its coverage of passwords exposed in breaches is limited.

Blocklist source: https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/Common-Credentials/10k-most-common.txt
SHA-256: 68782d6a4a19a4768d5f15dd66bd534e7a33055cc755411e33f16d18c50fdcce
Original license: SECLISTS-LICENSE.txt.

Design reference: https://pages.nist.gov/800-63-4/sp800-63b.html
Full compliance with the standard requires controls beyond this policy.

Auth uses scrypt hashing, random salts, HTTPS and rate limits on authentication
attempts. Passwords have no periodic expiration. Registration provides specific
validation errors. Login errors conceal whether the username exists.
Unit tests in backend/tests/unit/test_password_policy.py and Bruno security
cases 17–28 cover the policy. Random credentials for the administrative and
Locust fixtures satisfy these requirements.
