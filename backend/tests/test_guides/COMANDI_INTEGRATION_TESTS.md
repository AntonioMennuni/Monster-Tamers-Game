# Integration tests: commands and expected results

Run the PowerShell commands from the `lab_project` root directory.
Docker Desktop with the Linux engine and Docker Compose 2.24.4 or later are
required. Bruno CLI runs in a container; Python and Bruno do not need to be
installed on the host for automated execution.

From the project root, generate the certificates before the first run. For
manual PowerShell commands, import the Gateway certificate into the Windows
profile. On Linux, manual commands specify the CA bundle explicitly. On both
systems, the Bruno runner receives the CA bundle from Compose:

```powershell
.\scripts\make-secrets.ps1
Import-Certificate -FilePath .\backend\secrets\gateway\server.crt -CertStoreLocation Cert:\CurrentUser\Root
```

On Linux, from the `lab_project` root directory:

```bash
bash scripts/make-secrets.sh
```

The certificate does not need to be installed in Linux's trust store for the
automated runner: Compose mounts `backend/secrets/ca-bundle.pem` in the container
and configures Bruno to use it. For a manual Gateway request with `curl`, specify
the CA bundle to verify the certificate and hostname without disabling TLS
verification:

```bash
curl --cacert backend/secrets/ca-bundle.pem https://localhost:5300/health
```

If you use the Bruno GUI on Linux, configure `backend/secrets/ca-bundle.pem` as a
trusted CA in Bruno's TLS settings; it does not need to be imported globally into
the operating system.

## Real authentication

The script creates a technical administrator through the Auth CLI, using the
random password stored in the `test-admin-password` secret. The preparer and
runner perform real HTTPS logins; each phase gets a fresh token. The admin role
is used to create fixtures and inspect the four test players; registration cannot
assign this role.


## What is verified

The real Gateway, Auth, Catalog, Collection, Players, and Encounters services are
started along with their five real MySQL databases. Every test request enters
through the Gateway at `https://localhost:5300`. The frontend is not needed for
these API tests.

The Docker project `monster-tamers-integration` combines the main Compose file
with `backend/compose.integration.yaml`. It uses the project code and service
connections, with dedicated temporary ports and databases. The five MySQL
databases retain their separate private data networks. No stubs, volumes, or
containers from `monster-tamers-project` are used.

The tests exercise the complete system through the Gateway, including request
replay and data preparation. The Catalog's public expectations are reused from
the component test generator. The project Gateway adds `/api/v1/catalog` and
does not expose internal APIs; requests reserved for internal use or aimed at a
stub remain in the component tests.


## Full test run

Run the commands from the `lab_project` root directory.
Docker Desktop must be running.

On Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1
```

`Bypass` applies only to this PowerShell process and allows the local script to
run; it does not change the computer's permanent settings.

On Linux:

```bash
bash scripts/make-secrets.sh  # first run only, if the secrets do not exist
bash backend/tests/run_integration.sh
```

The script builds the images, starts the environment, prepares the players, and
runs the four Bruno phases in order. On success it prints
`Tutte le fasi di integrazione sono superate.` and exits with code `0`.
A failed request or check stops execution with a nonzero exit code. The
integration environment is removed even if a test fails; in that case, the
Gateway, Encounters, and Players logs are displayed.

To keep the environment running after a successful test:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1 -KeepRunning
```

With Bash, add `--keep-running`:

```bash
bash backend/tests/run_integration.sh --keep-running
```


## Suite phases and test data

The script runs these four Bruno folders **in sequence**. Each folder contains
numbered requests; their order matters because some requests use data created or
saved by earlier requests.

| Bruno folder (under `backend/tests/bruno/`) | What it checks |
|---|---|
| `integration/01-flusso` | Normal flow: Club edition catalog and JPEG images, propagated errors, basic teams and encounters, then 1v1/2v2/3v3 wins, XP, rewards, retries, history, and pagination. Includes the full-catalog case, where the reward is `exhausted` and no duplicate is added. |
| `integration/02-guasto` | Stops the real Players service after the profile has been read. Encounters stores the result and Collection applies the upgrade, but XP credit fails: the request returns HTTP `202` and remains `pending`; reading the profile through the Gateway returns `502`. |
| `integration/03-recupero` | Restarts Players and checks that new teams and encounters are blocked with `409` until `/resolve` completes the same encounter. Checks 150 XP, one reward, and no duplicated upgrade. |
| `integration/04-persistenza` | Restarts Players, Collection, and Encounters and checks that profiles, collections, and history can still be read from their respective databases. |

### Test players prepared before the phases

Before `01-flusso`, the script runs the temporary `prepare` service, which
executes `backend/tests/integration/prepare.py`. This program creates four
players through the real internal APIs without writing directly to the
databases. `integration-player` receives the three initial common monsters. The
other three receive initial XP and fixture epic monsters to make the win, reward,
recovery, and exhausted-catalog cases deterministic. These initial values are
test setup data, not XP earned from encounters.

Opponents are still selected randomly from the real catalog. The outcome of basic
encounters can therefore vary; assertions recalculate scores, outcomes, XP, and
upgrades from the returned snapshots. For cases requiring a guaranteed win,
`prepare.py` upgrades the epic monsters until their team score exceeds the initial
score of any possible opponent team. The catalog, game code, and databases are
not modified through SQL.

Initial XP is 0 for `integration-player`, 125 for `integration-winner` and
`integration-full`, and 100 for `integration-recovery`. The table shows the
**expected state after all four phases**, not the initial state or the state
after a single folder.

| Player | Expected final state after the full suite |
|---|---|
| `integration-player` | 0 XP; three initial common monsters. Used for the basic flow. |
| `integration-winner` | 325 XP; next threshold at 450 XP; four encounters; eight monsters: three starters, three fixture epics, and two rewards. |
| `integration-full` | 175 XP; one encounter; 40 distinct monsters. Encounters marks the 150 XP threshold `exhausted` because the player already owns the full catalog. |
| `integration-recovery` | 150 XP; one completed encounter; five monsters: three starters, one fixture epic, and one reward. This case includes recovery after XP credit fails. |

Players returns crossed thresholds to Encounters in `reward_thresholds`, but does
not store reward state. The suite checks reward selection and status in responses
and Encounters history, then verifies delivery by reading the collection again.


## Manual startup and Bruno GUI

This variable holds the shared parameters; keep using the same terminal.

```powershell
$integrationCompose = @('compose', '-p', 'monster-tamers-integration', '-f', 'backend/docker-compose.yml', '-f', 'backend/compose.integration.yaml')

# Start each full run with fresh test databases.
& docker @integrationCompose down
& docker @integrationCompose --profile tests build
& docker @integrationCompose up -d --wait --wait-timeout 240
& docker @integrationCompose ps
# Pass the password through stdin, not as a process argument.
(Get-Content backend/secrets/test-admin-password -Raw).Trim() | & docker @integrationCompose exec -T auth python manage.py security-admin --role admin --player-id security-admin
if ($LASTEXITCODE -ne 0) { throw 'Provisioning amministrativo fallito' }
& docker @integrationCompose --profile tests run --no-deps --rm prepare

# Log in only for manual requests and the GUI.
$login = Invoke-RestMethod https://localhost:5300/token -Method Post -ContentType application/x-www-form-urlencoded -Body @{
  grant_type = 'password'
  username = 'security-admin'
  password = (Get-Content backend/secrets/test-admin-password -Raw).Trim()
}
$headers = @{ Authorization = "Bearer $($login.access_token)" }

Invoke-RestMethod https://localhost:5300/health
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner
```

Expected: eleven backend containers are `healthy`, health returns `status: ok`,
and `integration-winner` has 125 XP. `prepare` and `runner` are temporary test
tools, not additional game microservices.

In Bruno, open `backend/tests/bruno`, select the **integration** environment,
set `accessToken` to `$login.access_token` (without the `Bearer` prefix), and run
only `integration/01-flusso` in numeric order. All requests and assertions
should pass. Run the same phase through the CLI with:

```powershell
& docker @integrationCompose --profile tests run --no-deps --rm runner run integration/01-flusso --env integration-docker --bail
$LASTEXITCODE
```

Do not run the entire `integration` folder in one Runner session: the phases
require the stops and restarts coordinated by the script. To run the full
sequence, including failure and recovery, recreate the environment and run the
script. Each phase initializes its own variables because separate runner
processes do not share memory from previous executions.

With the Gateway running, the TLS probe accepts the correct CA and checks that
an untrusted certificate and an incorrect hostname are rejected:

```powershell
python backend/tests/tls_probe.py https://localhost:5300/health --ca backend/secrets/ca-bundle.pem
```

The database check does not use default passwords or credentials in command-line
arguments. After keeping a test suite running with `-KeepRunning`:

```powershell
python backend/tests/verify-storage.py --project monster-tamers-integration
```

It verifies TLS connections with hostname checks, rejection of connections
without TLS or a password, non-root UIDs, and ciphertext in private fields
populated by the suite. It prints counts only, without records, keys, or credentials.

## How the real failure is injected

The integration Compose configuration sets the encounter delay to five seconds
using variables already supported by the application. The script starts the
Bruno phase in the background, watches the logs for a structured audit event
showing that the recovery player's profile was read, and stops Players during
that interval. Encounters can then save the outcome and apply the upgrade in
Collection, but cannot credit XP.

The `202 pending` check fails if Players is stopped at the wrong time; Docker
command success alone is not sufficient. Later tests verify the observable
consequences through real APIs. A lost response after reward delivery is not
simulated here; that specific case remains covered by component tests using the
controllable stub.


## Inspection and shutdown

With the environment still running:

```powershell
& docker @integrationCompose logs --tail 100 api-gateway us14-encounters players us06-collection
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner/encounters | ConvertTo-Json -Depth 15
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner/collection | ConvertTo-Json -Depth 10

# Removes only the integration project; temporary data is deleted.
& docker @integrationCompose down
```

`down -v` is not needed. A new full run must start with fresh databases:
`prepare.py` rejects players that already have XP or encounters from the suite.


## Files to modify and regeneration

- `generate_integration_bruno.py`: requests, expectations, and explanations for the four phases.
- `integration/prepare.py`: data preparation only, through real internal APIs.
- `run_integration.ps1` / `run_integration.sh`: build, startup, failure timing, and cleanup.
- `bruno/integration`: generated requests, with YAML and JavaScript comments in Italian.
- `docs/tests/integration.postman_collection.json`: export of the same requests, with descriptions.

After changing the definitions, regenerate the collection and rebuild the runner:

```powershell
python -B backend/tests/generate_integration_bruno.py
& docker @integrationCompose --profile tests build runner
```

The results actually observed, distinct from historical results, are recorded in
`docs/tests/ESITI_Bruno_CLI.md`. The Postman export is not a separate test run.
