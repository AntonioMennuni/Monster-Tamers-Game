# Unit test commands

Run PowerShell commands from the `lab_project` root. This guide covers only
pytest unit tests. For Bruno component or real-service integration tests, see
[COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md) and
[COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md).

## Security in the suite

Fixtures create temporary keys and signed tokens. Gameplay requests use a valid
bearer token; dedicated cases remove or alter it to verify rejections. Coverage
includes authentication, roles, ownership, scopes, expiration, hostile input,
encryption, integrity, and auditing without secrets. Security checks are not
disabled to make older cases pass.

## Run the complete suite

Python 3.12 or later and pytest are required. Create a virtual environment and
install the dependencies. Docker Desktop is not needed; networking and database
access are replaced with in-memory fakes.

### Windows

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
```

Run all unit tests:

```powershell
& $unitPython -B -m pytest backend/tests/unit -v --tb=line
```

### Linux

```bash
python3 --version  # Python 3.12 or later
python3 -m venv .venv-tests
.venv-tests/bin/python -m pip install -r backend/tests/requirements-unit.txt
.venv-tests/bin/python -B -m pytest backend/tests/unit -v --tb=line
```

To export a JUnit XML report:

```bash
mkdir -p tmp
.venv-tests/bin/python -B -m pytest backend/tests/unit -q --tb=line --junitxml=tmp/unit-results.xml
```

## Coverage

| File in `backend/tests/unit` | Cases | Main checks |
|---|---:|---|
| `test_game_rules.py` | 47 | Scores and rounding, teams, outcomes, XP, rarity upgrades, rewards, and matchmaking: 25% limits in 1v1/2v2/3v3, threshold rounding, team totals, and closest-team fallback. |
| `test_players_rules.py` | 59 | IDs and names, outcome-to-XP mapping, thresholds, cumulative totals, and receipts for prior credits. |
| `test_collection_rules.py` | 54 | Operation IDs, amounts, rarity caps, request fingerprints, and three common starters. |
| `test_catalog.py` | 34 | Parser, BOM, 40 monsters and 22/12/6 distribution, stable IDs and stats, club metadata, 40 JPEGs, SVG fallback, and 404. |
| `test_gateway.py` | 31 | Service and method selection, forwarding, Content-Type, errors, frontend headers, and preflight. |
| `test_http_helpers.py` | 34 | Required JSON fields, RPC bodies, dependency errors, timeouts, and invalid responses. |
| `test_effect_receipts.py` | 18 | Single and batch receipts, atomicity, conflicts, commit/rollback, and Collection database outages. |
| `test_encounter_recovery.py` | 13 | Checkpoints before delivery, errors at each phase, same-reward recovery, and 200/201/202 states. |
| `test_service_actions.py` | 34 | Rules-to-operation wiring, replay write suppression, rewards, upgrades, pagination, and readiness. |
| `test_password_policy.py` | 33 | 15/128 limits, passphrases, blocklist, repetition, username matching, invalid input, pre-write rejection, and whitespace-preserving hashes. |
| `test_security.py` | 93 | Authentication, JWT, roles, scopes, ownership, hostile input, encryption, and audit. |
| `test_tls_configuration.py` | 5 | CA and hostname verification for database connections. |
| `test_transactions.py` | 8 | Commit, rollback, cleanup, busy-player locks, and lock release after errors. |

`test_security.py` also covers JWT claims and password handling. TLS behavior
with real services and databases is covered by the component and integration
guides.

Expected values come from project rules and API contracts and are set before the
call. Matchmaking tests cover the inclusive 25% boundary, half-up rounding,
team-total scoring in 1v1/2v2/3v3, and fallback when no team is in range. They
replace `RNG.choice` to inspect eligible teams without depending on a random draw.

`conftest.py` imports each service module separately so every `db.py` and
`rules.py` remains associated with its service. An automatic fixture fails any
attempt to make a real HTTP or MySQL connection.

`unit_support.py` provides in-memory HTTP responses, cursors, and connections.
It does not execute SQL or start the component stub. Flask functions are called
directly inside a local `request`/`jsonify` context, without starting a server or
HTTP client.

Receipt tests cover Python decisions. SQL schema, real persistence, MySQL
behavior, and container communication are covered by component and integration
tests.

## Run selected groups

```powershell
# Players rules
& $unitPython -B -m pytest backend/tests/unit/test_players_rules.py -v --tb=line

# Collection rules and receipts
& $unitPython -B -m pytest backend/tests/unit/test_collection_rules.py backend/tests/unit/test_effect_receipts.py -v --tb=line

# Catalog parser and representations
& $unitPython -B -m pytest backend/tests/unit/test_catalog.py -v --tb=line

# Gateway forwarding and routing
& $unitPython -B -m pytest backend/tests/unit/test_gateway.py -v --tb=line

# Encounter rules and recovery
& $unitPython -B -m pytest backend/tests/unit/test_game_rules.py backend/tests/unit/test_encounter_recovery.py -v --tb=line

# Complete suite with a concise summary and XML report
& $unitPython -B -m pytest backend/tests/unit -q --tb=line --junitxml=tmp/unit-results.xml
$LASTEXITCODE
```

The exit code should be `0`; `--tb=line` keeps failure details concise. For
Bruno component tests, see [COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md).

## Club edition and password policy update

The current suite contains **463 cases**. To rerun only the newer areas:

```powershell
& $unitPython -B -m pytest backend/tests/unit/test_password_policy.py backend/tests/unit/test_catalog.py backend/tests/unit/test_gateway.py -v --tb=short
```

Use a virtual environment created on your own computer; one copied from another
PC may point to a missing interpreter. The Windows procedure uses a temporary
path to avoid writing the Python environment to the shared Drive folder.
