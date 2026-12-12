# Unit test commands, procedure and expected results

Run the commands from the `lab_project` root directory.
This guide covers only unit tests run with pytest.


## Security coverage

Fixtures create ephemeral keys and signed test tokens. Requests in gameplay
cases use a valid bearer token; dedicated cases remove or alter the token to
check rejection behavior. Coverage includes authentication, roles, ownership,
scopes, expiration, hostile input, encryption, integrity, and secret-free audit
logging. Security checks are not disabled to make older cases pass.


## Full test run

Python 3.12 or later and pytest are required. Create a virtual environment and
install the dependencies.

Run the commands from the `lab_project` root directory.
Docker Desktop is not needed: the network and databases are replaced with
in-memory test doubles.

On Windows:

These commands create the virtual environment and install the requirements.

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
```

This command runs all unit tests.  
  
  
```powershell
& $unitPython -B -m pytest backend/tests/unit -v --tb=line
```

On Linux:

```bash
python3 --version  # Python 3.12 o successivo
python3 -m venv .venv-tests
.venv-tests/bin/python -m pip install -r backend/tests/requirements-unit.txt
.venv-tests/bin/python -B -m pytest backend/tests/unit -v --tb=line
```

To export a JUnit XML report:

```bash
mkdir -p tmp
.venv-tests/bin/python -B -m pytest backend/tests/unit -q --tb=line --junitxml=tmp/unit-results.xml
```


## Test coverage and expected results

| File in `backend/tests/unit` | Cases | Tests included | Expected result |
|---|---:|---|---|
| `test_game_rules.py` | 47 | Scores and rounding, teams, outcomes, XP, rarity-based upgrades, rewards, and matchmaking: 25% limits for 1v1/2v2/3v3, threshold rounding, team totals, and fallback to the closest teams. | Each monster's score is rounded half up before team scores are added. Opponents match the team size and fall within the inclusive 25% band when possible. Otherwise, selection is random among the closest teams. |
| `test_players_rules.py` | 59 | IDs and names, outcome-to-XP mapping owned by Players, thresholds, cumulative totals, and receipts for past credits. | A win awards 50 XP, a draw 25, and a loss 0. A win at 125 XP returns 175 XP and the crossed threshold of 150. Replaying the event returns its original receipt. Changing its outcome raises a conflict. |
| `test_collection_rules.py` | 54 | Operation IDs, amounts, caps for the three rarities, request fingerprints, and three initial common monsters. | Initialization selects three distinct common monsters. Upgrades increase each stat up to its rarity cap. Reordering keys in an otherwise identical request preserves its fingerprint. |
| `test_catalog.py` | 34 | Parser, BOM, 40 monsters and 22/12/6 distribution, name-based IDs and stats, club names and metadata, 40 real JPEGs, SVG fallback, and 404. | The catalog contains 22 common, 12 rare, and 6 epic monsters with IDs based on card names and the documented base stats. A known monster serves its JPEG or a fallback SVG if its portrait is missing. An unknown ID returns `404`. |
| `test_gateway.py` | 31 | Service and method selection, data forwarding, Content-Type, errors, frontend headers, and preflight. | The Gateway forwards the request to the expected service using the original HTTP method and returns the upstream body, status, and content type. It handles browser preflight locally and preserves Auth's `Retry-After` header. |
| `test_http_helpers.py` | 34 | Required JSON fields, RPC contents, dependency errors, timeouts, and invalid responses. | JSON with missing or extra fields is rejected. Collection maps Catalog transport failures to `502`. Encounters distinguishes a timeout (`504`) from a connection failure (`502`). |
| `test_effect_receipts.py` | 18 | Single and batch receipts, atomicity, conflicts, commit/rollback, and Collection database unavailability. | Replaying an effect uses the saved receipt. A successful batch commits upgrades and receipts together. If a later monster is missing, the batch rolls back all new changes. |
| `test_encounter_recovery.py` | 13 | Checkpoints before delivery, errors at each phase, recovery of the same reward, and 200/201/202 states. | A completed new encounter returns `201`, a completed replay returns `200`, and an encounter with pending effects returns `202`. Recovery reuses the saved reward and its delivery ID. |
| `test_service_actions.py` | 34 | Rules-to-operation behavior: no writes on replay, valid rewards and upgrades, pagination, and readiness. | A repeated XP event causes no new write, an owned monster is skipped during reward delivery, and retrying an encounter returns the saved result. Invalid pagination is rejected before database access. Readiness reports success only after initialization. |
| `test_password_policy.py` | 33 | 15/128 limits, passphrases without composition requirements, blocklist, repetition, username matches, invalid input, rejection before writes, and hashing without trimming spaces. | Eligible passphrases of 15 to 128 characters are accepted. Invalid or blocked passwords are rejected before account creation. Registration stores only the hash and preserves spaces in the password. |
| `test_security.py` | 93 | Authentication, JWTs, roles, scopes, ownership, hostile input, encryption, and audit. | Protected routes reject missing or tampered tokens and enforce role, scope, and ownership checks. Modified ciphertext fails validation. Audit entries identify denied operations without exposing credentials. |
| `test_tls_configuration.py` | 5 | CA and hostname verification for database connections. | Each of the five database clients passes its configured CA file to the MySQL connector and enables both certificate and hostname verification. |
| `test_transactions.py` | 8 | Commits, rollbacks, closing resources, a busy player lock, and lock release after errors. | Successful writes commit and failed writes roll back. Connections close in both cases. A failed action releases its player lock. A caller that cannot acquire the lock skips the action and leaves the existing lock in place. |

`test_security.py` covers authentication, JWT claims, roles, scopes, data
ownership, hostile input, passwords, encryption, and auditing.
`test_tls_configuration.py` checks TLS configuration for database connections.
TLS checks with real services and databases are described in the component and
integration test guides.

Expected results come from the project rules and API contracts, with numeric
values determined before each call. Matchmaking tests check the 25% boundaries
(including the endpoints), half-up rounding, total team scores in 1v1, 2v2, and
3v3, and fallback behavior when no teams are within the band. They replace
`RNG.choice` to inspect eligible teams without depending on one random selection.

`conftest.py` imports the six service modules separately, keeping each `db.py`
and `rules.py` associated with its own service. An automatic fixture fails a
test if it attempts a real HTTP or MySQL connection.

`unit_support.py` provides in-memory HTTP responses, cursors, and connections.
It does not execute SQL or start the component test stub. For tests of Flask
functions, a local context provides `request` and `jsonify`, then the Python
function is called directly; no server or HTTP client is started.

Receipt tests check decisions made by the Python code. SQL schema, real
persistence, MySQL behavior, and communication between containers are covered
by the component and integration tests described in their respective guides.