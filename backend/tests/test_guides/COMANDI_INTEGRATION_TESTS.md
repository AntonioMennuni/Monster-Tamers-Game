# Integration test commands and expected results

Run PowerShell commands from the `lab_project` root. Docker Desktop with the
Linux engine and Docker Compose 2.24.4 or later are required. Bruno CLI runs in
the container; Python and Bruno do not need to be installed on the host.

Before the first run, create certificates. For manual PowerShell requests,
import the Gateway certificate into the Windows profile. Linux commands use the
CA bundle explicitly; Compose mounts it into Bruno on both systems.

```powershell
.\scripts\make-secrets.ps1
Import-Certificate -FilePath .\backend\secrets\gateway\server.crt -CertStoreLocation Cert:\CurrentUser\Root
```

On Linux:

```bash
bash scripts/make-secrets.sh
```

No system trust-store change is needed for the automatic runner. For a manual
Gateway request with curl, provide the CA bundle:

```bash
curl --cacert backend/secrets/ca-bundle.pem https://localhost:5300/health
```

For Bruno GUI on Linux, configure `backend/secrets/ca-bundle.pem` as a trusted
CA in Bruno's TLS settings; global OS import is unnecessary.

## Real authentication and services

The runner provisions a technical administrator through the Auth CLI using the
random password in `test-admin-password`. Preparation and Bruno log in over
real HTTPS; each phase receives a fresh token. The admin role provisions
fixtures and inspects four test players; registration cannot assign it.

The stack starts Gateway, Auth, Catalog, Collection, Players, Encounters, and
the five real MySQL databases. Verification requests enter through
`https://localhost:5300`; the frontend is not needed. The isolated project
`monster-tamers-integration` overlays `backend/compose.integration.yaml` on the
main Compose file and uses dedicated temporary ports and databases. MySQL data
networks stay private. No stubs, volumes, or containers from
`monster-tamers-project` are used.

The suite follows complete flows through the Gateway and reuses generated
requests and prepared data. The Gateway adds `/api/v1/catalog`; internal APIs
are not exposed publicly. Requests reserved for internal services or stubs
remain in component tests.

## Run the complete suite

Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1
```

`Bypass` applies only to this PowerShell process and does not change permanent
computer settings.

Linux:

```bash
bash scripts/make-secrets.sh  # only on first run, if secrets do not exist
bash backend/tests/run_integration.sh
```

The runner builds images, starts the environment, prepares players, and runs
four Bruno phases in order. Success prints `All integration phases passed.` and
returns exit code `0`. A failed request or assertion returns a nonzero code.
The environment is removed even after a failure; logs for Gateway, Encounters,
and Players are shown on failure.

To keep a successful environment running:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1 -KeepRunning
```

Or with Bash:

```bash
bash backend/tests/run_integration.sh --keep-running
```

## Phases and prepared data

The runner executes these four Bruno folders **in sequence**. Numbered requests
depend on data created or saved by earlier requests.

| Folder under `backend/tests/bruno/` | Coverage |
|---|---|
| `integration/01-flusso` | Normal flow: catalog and JPEGs, propagated errors, teams, base encounters, 1v1/2v2/3v3 wins, XP, rewards, retries, history, and pagination. Also checks exhausted rewards when the player owns all 40 monsters. |
| `integration/02-guasto` | Stops the real Players service after its profile read. Encounters saves the result and Collection applies the upgrade, but XP credit fails: response is HTTP `202`, state is `pending`, and profile reads through the Gateway return `502`. |
| `integration/03-recupero` | Restarts Players and verifies that team changes and new encounters return `409` until `/resolve` completes the same encounter. Checks 150 XP, one reward, and no duplicate upgrade. |
| `integration/04-persistenza` | Restarts Players, Collection, and Encounters and verifies that profiles, collections, and history remain in their databases. |

Before `01-flusso`, the temporary `prepare` service runs
`backend/tests/integration/prepare.py`. It creates four players through real
internal APIs, without writing directly to databases. `integration-player`
gets three common starters; the other players get initial XP and fixture epics
for deterministic win, reward, recovery, and exhausted-catalog cases. These
starting values are test fixtures, not encounter XP.

Opponents still come randomly from the real catalog. Base encounter outcomes
may vary; assertions recalculate scores, outcomes, XP, and upgrades from saved
snapshots. For guaranteed wins, `prepare.py` upgrades epics until the team score
exceeds every possible opponent team. SQL does not modify the catalog, game
code, or databases.

Initial XP: `integration-player` 0, `integration-winner` and `integration-full`
125, and `integration-recovery` 100. The table shows the expected state **after
all four phases**, not initial state or a single phase.

| Player | Expected final state |
|---|---|
| `integration-player` | 0 XP; three common starters; used for the base flow. |
| `integration-winner` | 325 XP; next threshold 450; four encounters; eight monsters: three starters, three fixture epics, and two rewards. |
| `integration-full` | 175 XP; one encounter; all 40 monsters. The 150 XP reward is `exhausted`. |
| `integration-recovery` | 150 XP; one completed encounter; five monsters: three starters, one fixture epic, and one reward. Includes recovery after failed XP credit. |

Players returns crossed thresholds to Encounters in `reward_thresholds`, but
does not store reward state. The suite checks reward choice and status in
Encounters responses/history, then verifies delivery by reading Collection.

## Manual startup and Bruno GUI

Use this Compose array in one PowerShell terminal:

```powershell
$integrationCompose = @('compose', '-p', 'monster-tamers-integration', '-f', 'backend/docker-compose.yml', '-f', 'backend/compose.integration.yaml')
& docker @integrationCompose down
& docker @integrationCompose --profile tests build
& docker @integrationCompose up -d --wait --wait-timeout 240
& docker @integrationCompose ps
(Get-Content backend/secrets/test-admin-password -Raw).Trim() | & docker @integrationCompose exec -T auth python manage.py security-admin --role admin --player-id security-admin
if ($LASTEXITCODE -ne 0) { throw 'Administrative provisioning failed' }
& docker @integrationCompose --profile tests run --no-deps --rm prepare
```

For manual requests and GUI use only, log in and retain the bearer header:

```powershell
$login = Invoke-RestMethod https://localhost:5300/token -Method Post -ContentType application/x-www-form-urlencoded -Body @{
  grant_type = 'password'
  username = 'security-admin'
  password = (Get-Content backend/secrets/test-admin-password -Raw).Trim()
}
$headers = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod https://localhost:5300/health
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner
```

Expected: eleven backend containers are `healthy`, health is `status: ok`, and
`integration-winner` starts with 125 XP. `prepare` and `runner` are temporary
tools, not game microservices.

In Bruno, open `backend/tests/bruno`, select **integration**, set `accessToken`
to `$login.access_token` without `Bearer`, and run only `integration/01-flusso`
in numeric order. All requests and assertions should pass. The equivalent CLI
command is:

```powershell
& docker @integrationCompose --profile tests run --no-deps --rm runner run integration/01-flusso --env integration-docker --bail
$LASTEXITCODE
```

Do not run the entire integration folder in one Runner: the phases require
coordinated stops and restarts. Recreate the environment and use the full script
to run outage and recovery. Each phase initializes its own variables because
separate runners do not share memory.

With Gateway running, the TLS probe accepts the trusted CA and rejects an
untrusted certificate and mismatched hostname:

```powershell
python backend/tests/tls_probe.py https://localhost:5300/health --ca backend/secrets/ca-bundle.pem
```

To inspect storage after keeping the environment running:

```powershell
python backend/tests/verify-storage.py --project monster-tamers-integration
```

It checks hostname-verified TLS, rejection without TLS or a password, non-root
UIDs, and ciphertext in populated private fields. It prints counts only, never
records, keys, or credentials.

## How the real outage is coordinated

Compose sets a five-second encounter delay using existing application
variables. The script starts Bruno in the background, watches Players logs for
the recovery player's structured profile-read audit event, and stops Players
during that interval. Encounters can save the result and Collection can apply
the upgrade, but XP cannot be credited.

The `202 pending` check fails if the service is stopped at the wrong time; a
successful Docker stop alone is insufficient. Later tests check observable
effects through real APIs. Loss of a response after reward delivery is not
simulated here; the controlled-stub component suite covers that case.

## Inspect and stop

```powershell
& docker @integrationCompose logs --tail 100 api-gateway us14-encounters players us06-collection
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner/encounters | ConvertTo-Json -Depth 15
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner/collection | ConvertTo-Json -Depth 10
& docker @integrationCompose down
```

`down -v` is not needed. A complete rerun must start with new databases;
`prepare.py` rejects players that already have XP or encounters from the suite.

## Files to edit and regeneration

- `generate_integration_bruno.py`: requests, expectations, and phase explanations.
- `integration/prepare.py`: fixture setup through real internal APIs only.
- `run_integration.ps1` / `run_integration.sh`: build, startup, outage coordination, and cleanup.
- `bruno/integration`: generated requests and YAML/JavaScript comments.
- `docs/tests/integration.postman_collection.json`: matching Postman export and descriptions.

After changing case definitions, regenerate and rebuild the runner:

```powershell
python -B backend/tests/generate_integration_bruno.py
& docker @integrationCompose --profile tests build runner
```

Observed results, separate from historical results, are recorded in
`docs/tests/ESITI_Bruno_CLI.md`. The Postman export is not a separate test run.
