# Club edition and password policy verification

The results below are from the run before atomic batch upgrades were added. The
new unit and component tests are included automatically in the pipeline; the next
push or pull request will report updated results.

The tests cover the approved catalog and the 15-128 character password policy.
They do not change formulas, XP, rewards, matchmaking, or player data. Component,
integration, and security suites use dedicated Docker projects: they do not stop
`monster-tamers-clubs` or delete its volumes.

## Observed results

| Suite | Result |
|---|---:|
| pytest | 464 passed |
| Bruno component | 123 requests passed |
| Bruno integration | 94 requests passed |
| Bruno API security | 28 requests passed |

Test environments were stopped afterward. Logs and the local JUnit report are in `tmp/`.

## Verified changes

- All 40 monsters retain their IDs, rarities, and original values; club metadata and new names are included.
- All 40 portraits are real JPEG files; arbitrary paths are rejected, the endpoint is protected, and SVG remains the fallback.
- JPEGs from all three rarities were fetched directly from Catalog and through the Gateway.
- Passwords allow 15-128 characters, with no uppercase, digit, or symbol requirement.
- Common, repetitive, username-matching, too-short, too-long, and non-printable passwords are rejected.
- Registration and login work with a 15-character passphrase; spaces are preserved and only the scrypt hash is stored.
- Existing gameplay, replay, reward, outage, recovery, and persistence flows were rerun.

Administrative fixture and Locust passwords remain compatible; they are already random 64-character values and do not need to be shortened or exempted from the policy. Numeric data and final integration fixture states remain unchanged.

### 1. Generate Bruno collections and Postman exports

```powershell
python -B backend/tests/generate_bruno.py
python -B backend/tests/generate_integration_bruno.py
python -B backend/tests/generate_password_policy_bruno.py
```

These commands write requests and their comments; they do not run tests. The
third generator handles security cases 17-28; the first 16 remain unchanged.
Updated functional Postman exports are in `docs/tests/`.

### 2. Unit tests with pytest

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
& $unitPython -B -m pytest backend/tests/unit -q --tb=short --junitxml=tmp/unit-results.xml
```

Expected: **464 passed**, exit code 0. This suite does not need containers.
Create the virtual environment on your own computer; do not reuse one copied
from another team member's computer.

### 3. Local copy for Docker, component, integration, and security suites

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

Run one runner at a time and confirm exit code 0 before starting the next.
`make-secrets.ps1` preserves existing keys and renews test tokens. The local copy
avoids bind mounts from the virtual Drive folder; the preparation script removes
only Bruno YAML files in the copy that no longer exist in the source. After more
changes, copy again from the original folder, not from Temp.

Expected counts:

| Suite | Requests |
|---|---:|
| Catalog component | 11 |
| Players component | 23 |
| Collection component | 35 |
| Encounters component | 54 |
| Component total | 123 |
| Integration: flow / outage / recovery / persistence | 70 / 5 / 10 / 9 |
| Integration total | 94 |
| API security | 28 |

HTTP 400, 401, 403, 404, 409, 502, or 504 can be expected outcomes for a case;
check that its assertions pass and the suite summary is successful. The outage
phase stops the real Players service at the point observed in its logs; the
runner restarts it for recovery.

### Bruno GUI

Open the collection in `backend/tests/bruno`; do not keep an older imported copy.
For component, integration, and security suites, follow
[COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md),
[COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md), and
[COMANDI_SECURITY_TESTS.md](COMANDI_SECURITY_TESTS.md), respectively. The
integration order and service stops/restarts are required in the GUI as well.

## Manual frontend checklist

The suites above verify APIs and logic; they do not assess colors or layout. With
the regular game running at `https://localhost:8080`, press Ctrl+F5 and:

1. Check that login and registration use navy and gold with the three decorative cards.
2. Switch between Sign in and Register: no fixed policy description should appear; invalid-password errors remain visible.
3. Sign in and inspect the catalog, collection, and details: images appear, with no UEFA label or ranking number on cards.
4. Confirm the home page has no Bayern Munich badge, `?` button, or profile ellipsis.
5. Change the lineup, save the team, and reload; the selection should persist.
6. Change the lineup again and start an encounter; it should save automatically, and opponents should appear only after the result completes.
7. Check the page at desktop width and on a narrow screen.

The Locust performance run was not repeated for this update; earlier reports are
historical and do not measure the cost of loading the new images in the browser.
Passing these functional suites does not imply a new full Docker image scan.
