# Component test commands and procedure

Run the commands from the `lab_project` root directory. This guide includes PowerShell procedures for Windows and Bash procedures for Linux.

This guide describes the component tests run with Bruno. For unit tests, see
[COMANDI_UNIT_TESTS.md](COMANDI_UNIT_TESTS.md); for integration tests involving real
services through the Gateway, see [COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md).

## Full test run

Run the commands from the `lab_project` root directory.
Docker Desktop must be running.

On Windows:

Generate the secrets on the first run, then start the PowerShell runner:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
```

On Linux:

Generate the secrets on the first run, then start the Bash runner:

```bash
bash scripts/make-secrets.sh
bash backend/tests/run_component_tests.sh
```

Both runners test the same four components and use the same Docker environments.
They automatically read the offline token from the secrets. The token is signed
with a separate test key and is not accepted by production services. Auth is not
started; each component verifies the signature locally, as it does in production.
The token expires after two hours. To renew it, rerun the secrets script for your
operating system.


## Using the Bruno GUI

In the Bruno GUI, set the **accessToken** variable in the selected environment to
the contents of `backend/secrets/component-token` (a single line). Do not add
`Bearer` to the value; requests add it automatically. Keep the token only in your
local environment; do not save it in the repository or screenshots. Import
`backend/secrets/ca-bundle.pem` into Bruno as a trusted CA and keep TLS
verification enabled.


## 1. Preparing the components

Start Docker Desktop with the Linux engine. Verify it is available:

```powershell
docker version
```

Both Client and Server should be listed. The regular backend and frontend are
not required and may remain running: component test projects, names, ports, and
databases are separate. None of the commands here modifies regular backend data.

Before the first test, generate the certificates from the project root and trust
the self-signed certificates required by manual PowerShell requests:

```powershell
.\scripts\make-secrets.ps1
Get-ChildItem .\backend\secrets -Filter server.crt -Recurse | ForEach-Object {
  Import-Certificate -FilePath $_.FullName -CertStoreLocation Cert:\CurrentUser\Root
}
```

Certificate generation is a one-time step. The second command imports the
public certificates into the current Windows user profile. Bruno CLI in the
container uses the CA bundle mounted by Compose directly.

| Component | Compose file | Real service | Controllable stub |
|---|---|---|---|
| Catalog | `backend/compose.catalog.yaml` | `https://localhost:5101` | None |
| Players | `backend/compose.players.yaml` | `https://localhost:5103` | None |
| Collection | `backend/compose.collection.yaml` | `https://localhost:5102` | `https://localhost:5202` |
| Encounters | `backend/compose.encounters.yaml` | `https://localhost:5104` | `https://localhost:5204` |

Each environment starts only the microservice under test and its test MySQL
database. For Collection, the stub replaces Catalog; for Encounters, it replaces
Catalog, Collection, and Players. The component's own database is real, dedicated,
and temporary (`tmpfs`), with no regular backend volumes. The Gateway and other
real application microservices are not started.


## 2. Building the Bruno runner (once)

The runner image contains Bruno CLI 4.3.0, system CA certificates, and the same
YAML requests that can be opened in the GUI. Node and Bruno CLI do not need to be
installed on the host for this method.

```powershell
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

The requests are included in the image; no bind mount of the Google Drive folder
is used. Rebuild the image after changing collection files.


## 3. Catalog

```powershell
docker compose -f backend/compose.catalog.yaml up --build -d --wait --wait-timeout 180
docker compose -f backend/compose.catalog.yaml ps
Invoke-RestMethod https://localhost:5101/health
docker compose -f backend/compose.catalog.yaml --profile tests run --rm runner
$LASTEXITCODE
```

Expected: the service and database are `healthy`, health returns `status: ok`,
all 11 Bruno requests pass, and the exit code is `0`. The suite checks 40
monsters (22/12/6), rarity filtering, club names and metadata, JPEGs for all
three rarities, and 400/404 errors. Requests use the canonical routes
`/monsters`, `/monsters/{monster_id}` e `/monsters/{monster_id}/image`.
The role matrix for players, US-06, and US-14 is checked by the security unit
tests in `backend/tests/unit/test_security.py`.

Stop only the Catalog environment:

```powershell
docker compose -f backend/compose.catalog.yaml down
```


## 4. Players

```powershell
docker compose -f backend/compose.players.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5103/health
docker compose -f backend/compose.players.yaml --profile tests run --rm runner
$LASTEXITCODE
docker compose -f backend/compose.players.yaml down
```

Expected: 23 requests pass and the exit code is `0`. A test player with a new ID
is created on each run. The suite checks 50/25/0 XP, retries and conflicts, the
125 -> 175 XP transition, the next threshold at 300, and cumulative XP that is
not consumed. The service returns crossed thresholds and does not store reward
delivery state. Invalid input and resources produce 400/404/409. A past event
is also replayed after later credits: its response still contains 175 XP and
threshold `[150]`, while the current profile remains at 300 XP.


## 5. Collection with a Catalog stub

```powershell
docker compose -f backend/compose.collection.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5102/health
Invoke-RestMethod https://localhost:5202/health
docker compose -f backend/compose.collection.yaml --profile tests run --rm runner
$LASTEXITCODE
docker compose -f backend/compose.collection.yaml down
```

Expected: all 38 requests pass and the exit code is `0`. The suite also checks
that two upgrades are applied in a single request and are not duplicated on
retry. The stub contains exactly three common monsters, each with all stats at
100; initial assignment must return those three distinct monsters. The suite
checks idempotency, actual Catalog calls, rewards without duplicates, a +10
upgrade, retries without double increments, maximum values, invalid input, and
Catalog errors, non-JSON responses, and timeouts.

The current Collection contract also maps a Catalog timeout to
`502 catalog_unavailable`; a 504 is not expected for this service.


## 6. Encounters with stubbed dependencies

```powershell
docker compose -f backend/compose.encounters.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5104/health
Invoke-RestMethod https://localhost:5204/health
docker compose -f backend/compose.encounters.yaml --profile tests run --rm runner
$LASTEXITCODE
docker compose -f backend/compose.encounters.yaml down
```

Expected: all 54 requests pass and the exit code is `0`. Controlled opponents
make wins, draws, and losses reproducible. The suite checks teams, ownership,
scores, XP and upgrade commands, history/snapshots, retries, rewards, and a full
catalog. The stub records incoming calls, allowing assertions on their contents
and count.

For recovery, the response is lost AFTER a simulated delivery. The encounter
must be `202 pending`; another encounter and team changes must be rejected with
409. `/resolve` must complete the same result without choosing another reward,
duplicating an effect, or sending a confirmation to Players. Initial timeouts
produce 504; dependency errors produce 502.


## 7. Running the same cases in the Bruno 4 GUI

1. Open the existing collection in `backend/tests/bruno`.
2. Start the Compose environment for the component using the `up` command above.
3. Select the `catalog-component`, `players-component`,
   `collection-component` oppure `encounters-component`.
4. Set `accessToken` as described above; run the entire matching folder in the
   Runner, in numeric file order.
5. All requests and assertions should pass.
6. Stop the component's Compose environment with its corresponding `down` command.

All request files use OpenCollection YAML, as in the slides; they are not mixed
with `.bru` files. The `*-docker` environments are for the containerized runner
and use internal DNS names; the `*-component` environments use localhost for the
host GUI.

The first request initializes the new player's runtime variables. To rerun a
single request that uses `playerId`, `ownedId`, or `encounterId`, first run the
setup requests that populate those variables. Stub fault and recovery requests
are part of the sequence.


## 8. Inspecting the stub manually

With the Encounters Compose environment running:

```powershell
Invoke-RestMethod https://localhost:5204/__calls | ConvertTo-Json -Depth 12
Invoke-RestMethod https://localhost:5204/__state | ConvertTo-Json -Depth 12
```

`/__calls` displays the method, path, and body received by the service; `__state`
shows simulated effects. To reset the stub and configure a deliberate error:

```powershell
Invoke-RestMethod https://localhost:5204/__reset -Method Post
$faultBody = @{fault = @{target = 'catalog'; mode = 'error'}} | ConvertTo-Json -Depth 4
Invoke-RestMethod https://localhost:5204/__configure -Method Post -ContentType application/json -Body $faultBody
```

To restore normal responses:

```powershell
Invoke-RestMethod https://localhost:5204/__configure -Method Post -ContentType application/json -Body '{"fault":null}'
```

Use port 5202 for Collection. Do not reset the stub during a sequence already
in progress; rerun the folder from the beginning to restart consistently.


## 9. If a request is marked red

Read the case name and compare the expected and actual results. Deliberate HTTP
400/404/409, 502/504, and 202 responses count as successes when that is what the
case expects. `$LASTEXITCODE` must be 0; any other value indicates a suite error.

Example: read the Encounters and stub logs:

```powershell
docker compose -f backend/compose.encounters.yaml logs --tail 100 service dependencies database
```

For Catalog or Players, omit `dependencies`. If a port is already in use, check
`docker ps` before starting another environment on that port. Test databases are
removed when the test project is stopped and removed; `down -v` and resetting the
regular backend volumes are not required.


## Export and maintenance

`docs/tests/component.postman_collection.json` is the Postman-compatible export
of the same requests and expectations; Bruno is used for the reference runs.
`backend/tests/generate_bruno.py` keeps the YAML and export aligned. It does not
need to be run to use the collection.

Comments in unit tests explain the initial data, the rule being checked, and the
expected result. Each YAML request states its purpose, recipient (real service
or stub), and expected HTTP status. JavaScript comments explain assertions and
variables saved for later cases. The Postman export contains the same information
in request descriptions and scripts. The generator preserves these annotations
when it regenerates the files.

```powershell
# Only if case definitions in the generator have changed:
python -B backend/tests/generate_bruno.py
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

The actually observed result is recorded in `docs/tests/ESITI_Bruno_CLI.md`.

To explicitly verify TLS while a component is running, run this check from the
project root and choose the URL of the active service:

```powershell
python backend/tests/tls_probe.py https://localhost:5101/health --ca backend/secrets/ca-bundle.pem
```

The check confirms that the trusted certificate works, then expects rejection
when the CA is missing or the hostname does not match. For the other components,
use port `5102`, `5103`, or `5104`.

