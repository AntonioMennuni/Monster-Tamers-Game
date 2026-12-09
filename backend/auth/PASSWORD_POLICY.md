# Password policy

Auth applies the same rule during registration, login, and CLI account creation:
passwords must contain 15-128 printable characters. Spaces are allowed; uppercase,
numbers, and symbols are not required. Passwords are never truncated, modified,
or written to logs.

The server rejects passwords in the local SecLists blocklist, predictable game-related
choices, passwords identical to the username, and passwords made entirely of a short
repeated sequence. Blocklist comparison ignores case and whitespace; this normalization
is used only for checking and never for hashing. The local check requires no external
service and cannot detect every password exposed in a data breach.

Blocklist source: https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/Common-Credentials/10k-most-common.txt
File SHA-256: 68782d6a4a19a4768d5f15dd66bd534e7a33055cc755411e33f16d18c50fdcce
Original license: SECLISTS-LICENSE.txt.

Policy reference: https://pages.nist.gov/800-63-4/sp800-63b.html
This policy alone does not constitute full compliance with the standard.

Scrypt hashing, random salts, HTTPS, and authentication attempt limits remain enabled.
Passwords do not expire periodically. Registration shows specific validation errors;
login does not reveal whether a username exists. The policy is covered by unit tests in
backend/tests/unit/test_password_policy.py and Bruno security cases 17-28. Random
credentials used by administrative fixtures and Locust remain compatible.
