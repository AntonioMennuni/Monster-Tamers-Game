# Club edition and new password policy verification

The results below are from the run before the atomic upgrade batch was added.
The new unit and component tests are included automatically in the pipeline; the
next push or pull request will produce updated results.

The tests cover the approved catalog and the 15–128 character password policy.
They do not change formulas, XP, rewards, matchmaking, or player data. Component,
integration, and security tests use dedicated Docker projects: they do not stop
`monster-tamers-clubs` or delete its volumes.

## Observed results

| Test suite | Result |
|---|---:|
| pytest | 464 passed |
| Bruno component tests | 123 requests passed |
| Bruno integration tests | 94 requests passed |
| Bruno API security tests | 28 requests passed |

The test environments were stopped at the end. Local logs and the JUnit report
are stored in the `tmp/` directory.

## Verified changes

- Original IDs, rarities, and values are preserved for all 40 monsters; club names and metadata are updated.
- All 40 portraits are real JPEGs; paths cannot be arbitrarily selected, the endpoint is protected, and SVG fallback is available.
- JPEGs for all three rarities are retrieved directly from Catalog and through the Gateway.
- Passwords are 15–128 characters; uppercase letters, digits, and symbols are not required.
- Common, repetitive, username-matching, too-short, too-long, and non-printable passwords are rejected.
- Registration and login work with an exactly 15-character passphrase; spaces are preserved and only the scrypt hash is stored.
- Existing gameplay, replay, reward, failure, recovery, and persistence flows were rerun.

The fixture administrator and Locust passwords remain valid; both are already
random 64-character values, so they do not need to be shortened and the policy
does not need to be disabled. Numeric data and final states for integration test
fixtures remain unchanged.

### 1. Generating the Bruno and Postman collections

```powershell
python -B backend/tests/generate_bruno.py
python -B backend/tests/generate_integration_bruno.py
python -B backend/tests/generate_password_policy_bruno.py
```

These commands write the requests and their comments; they do not run the tests.
The third command handles cases 17–28 in `security`; the first 16 remain unchanged.
Updated functional Postman exports are in `docs/tests/`.

### 2. Unit tests with pytest

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
& $unitPython -B -m pytest backend/tests/unit -q --tb=short --junitxml=tmp/unit-results.xml
```

Expected: **464 passed**, exit code 0. Containers are not required for this suite.
Create the virtual environment on your own computer; do not reuse one copied
from another group member's computer.

### 3. Local copy for Docker, component, integration, and security tests

```powershell
.\scripts\make-secrets.ps1
$projectSource = $PWD.Path
$runRoot = & .\scripts\prepare-workspace.ps1
Set-Location -LiteralPath $runRoot

powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1

Set-Location -LiteralPath $projectSource
```

Run one test runner at a time and verify that it exits with code 0 before starting
the next. `make-secrets.ps1` preserves existing keys and renews test tokens. The
local copy avoids bind mounts from the virtual Drive folder; the preparation
script removes obsolete Bruno YAML files from that copy only. After further
changes, create a new copy from the original folder, not from Temp.

Expected results:

| Test suite | Requests |
|---|---:|
| Catalog component | 11 |
| Players component | 23 |
| Collection component | 35 |
| Encounters component | 54 |
| Component total | 123 |
| Integration: flow / failure / recovery / persistence | 70 / 5 / 10 / 9 |
| Integration total | 94 |
| API security | 28 |

An HTTP 400, 401, 403, 404, 409, 502, or 504 response may be expected for a case;
the assertions and final summary determine success. The failure phase really
stops Players at the correct point, as observed in the logs; the runner restarts
it for recovery.

### Using the Bruno GUI

Open the `backend/tests/bruno` collection without keeping an outdated imported
copy. For component, integration, and security tests, follow respectively
[COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md),
[COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md) e
[COMANDI_SECURITY_TESTS.md](COMANDI_SECURITY_TESTS.md).
The integration test order and service stops/restarts are still required when
using the GUI.

## Manual frontend checklist

The suites above check APIs and logic; they do not determine whether the colors
and layout are correct. With the regular game running at `https://localhost:8080`,
press Ctrl+F5 and:

1. Check the login and registration screens in navy and gold, with the three decorative cards.
2. Switch between Login and Register: no fixed policy description should appear, and invalid-password errors should remain visible.
3. Sign in and check the catalog, collection, and details: images should load, and cards should show no UEFA label or ranking number.
4. Check that the home page has no Bayern Munich badge, `?` button, or profile ellipsis.
5. Change the lineup, click Save Team, and reload; the selection should persist.
6. Change the lineup again and start an encounter; the lineup should save automatically, and opponents should appear only after the result is complete.
7. Check the page at desktop width and on a narrow screen.

The Locust performance test is not rerun in this update. Previous reports remain
historical and do not measure the cost of the new browser image loading. Passing
these functional suites does not imply a new full Docker image scan.
