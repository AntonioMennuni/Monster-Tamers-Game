# Unit test commands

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


### What the unit tests cover

| File in `backend/tests/unit` | Cases | Tests included |
|---|---:|---|
| `test_game_rules.py` | 47 | Scores and rounding, teams, outcomes, XP, rarity-based upgrades, rewards, and matchmaking: 25% limits for 1v1/2v2/3v3, threshold rounding, team totals, and fallback to the closest teams. |
| `test_players_rules.py` | 59 | IDs and names, outcome-to-XP mapping owned by Players, thresholds, cumulative totals, and receipts for past credits. |
| `test_collection_rules.py` | 54 | Operation IDs, amounts, caps for the three rarities, request fingerprints, and three initial common monsters. |
| `test_catalog.py` | 34 | Parser, BOM, 40 monsters and 22/12/6 distribution, unchanged historical IDs and stats, club names and metadata, 40 real JPEGs, SVG fallback, and 404. |
| `test_gateway.py` | 31 | Service and method selection, data forwarding, Content-Type, errors, frontend headers, and preflight. |
| `test_http_helpers.py` | 34 | Required JSON fields, RPC contents, dependency errors, timeouts, and invalid responses. |
| `test_effect_receipts.py` | 18 | Single and batch receipts, atomicity, conflicts, commit/rollback, and Collection database unavailability. |
| `test_encounter_recovery.py` | 13 | Checkpoints before delivery, errors at each phase, recovery of the same reward, and 200/201/202 states. |
| `test_service_actions.py` | 34 | Rules-to-operation behavior: no writes on replay, valid rewards and upgrades, pagination, and readiness. |
| `test_password_policy.py` | 33 | 15/128 limits, passphrases without composition requirements, blocklist, repetition, username matches, invalid input, rejection before writes, and hashing without trimming spaces. |
| `test_security.py` | 93 | Authentication, JWTs, roles, scopes, ownership, hostile input, encryption, and audit. |
| `test_tls_configuration.py` | 5 | CA and hostname verification for database connections. |
| `test_transactions.py` | 8 | Commits, rollbacks, closing resources, a busy player lock, and lock release after errors. |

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