# Component test commands, procedure and expected results

Run the commands from the `lab_project` root directory. The component suites
can be run in two ways: manually with the Bruno GUI, or with Bruno CLI inside
the Docker runner container. The complete runner scripts are a separate option
that execute all four suites in sequence.

## Test coverage and expected results

| Component | Tests included | Expected result |
|---|---|---|
| Catalog | 11 requests: 40 monsters and rarity distribution (22/12/6), rarity filtering, club names and metadata, JPEG images for each rarity, invalid rarity, and missing monsters/images. | All assertions pass. Valid catalog and image requests succeed; invalid rarity returns `400`, and missing resources return `404`. |
| Players | 23 requests: `50/25/0` XP awards, retries and conflicts, the `125 → 175` XP transition, the next threshold at `300`, cumulative XP, replay of an old event, and invalid input/resources. | All assertions pass. Repeated events do not credit XP twice; an old event returns its original result without changing the current profile. Invalid inputs/resources return the expected `400`, `404`, or `409`. |
| Collection | 38 requests: three distinct initial common monsters, idempotent initialization and rewards, Catalog calls, batched upgrades, retries, stat limits, invalid input, and Catalog errors, invalid JSON, and timeouts. | All assertions pass. Repeated operations do not duplicate monsters or upgrades; two upgrades are applied in one request. A Catalog timeout returns `502 catalog_unavailable`. |
| Encounters | 54 requests: teams and ownership, 1v1/2v2/3v3 scores and outcomes, XP and upgrade commands, history/snapshots, retries, rewards, dependency failures, and recovery after a delivery response is lost. | All assertions pass. Controlled cases produce the expected win/draw/loss. A pending encounter returns `202`, blocks conflicting actions with `409`, and `/resolve` completes the same encounter without duplicating effects or rewards. Initial timeouts return `504`; dependency errors return `502`. |

For every suite, expected error statuses are successful test outcomes when they
match the assertion for that case. In the Bruno CLI runner, the suite passes
when all requests and assertions pass and its process exits with code `0`.

## Full test run

Docker Desktop must be running. Generate the secrets on the first run, then
start the platform-specific script.

On Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
```

On Linux:

```bash
bash scripts/make-secrets.sh
bash backend/tests/run_component_tests.sh
```

Both scripts build and run the same four isolated Docker Compose environments
in sequence. Each uses Bruno CLI in the runner container and reads the offline
test token from the generated secrets. The token uses a separate test key that
production services do not accept. Auth is not started; each tested component
verifies the token locally. The token expires after two hours; regenerate the
secrets when it needs renewal.

The rest of this guide explains the two manual alternatives component by
component. Do not run these procedures at the same time as the full test script.

## Running individual component tests with the Bruno GUI

This procedure uses the Bruno desktop application on the host. It does not use
the `runner` container or require Bruno CLI to be installed. Start the relevant
Compose environment, then send requests from the GUI to its published localhost
ports.


FROM NOW ON, FOR THE SAKE OF SEMPLICITY THERE WILL BE ILLUSTRATED ONLY WINDOWS COMMANDS


### GUI setup

Start Docker Desktop with the Linux engine and verify that both Docker Client
and Server are listed:

```powershell
docker version
```

For the first run, generate the secrets from the project root and import the
self-signed certificates required by manual PowerShell health checks:

```powershell
.\scripts\make-secrets.ps1
Get-ChildItem .\backend\secrets -Filter server.crt -Recurse | ForEach-Object {
  Import-Certificate -FilePath $_.FullName -CertStoreLocation Cert:\CurrentUser\Root
}
```

In Bruno, open the collection in `backend/tests/bruno`. Set the selected
environment's `accessToken` variable to the single-line contents of
`backend/secrets/component-token`; do not prepend `Bearer`. Import
`backend/secrets/ca-bundle.pem` as a trusted CA and keep TLS verification
enabled. Keep the token in the local Bruno environment only.

The regular backend and frontend are not required and may remain running. The
component environments use separate project names, ports, and temporary test
databases, so they do not modify regular backend data.

| Component | Compose file | Service URL | Stub URL |
|---|---|---|---|
| Catalog | `backend/compose.catalog.yaml` | `https://localhost:5101` | None |
| Players | `backend/compose.players.yaml` | `https://localhost:5103` | None |
| Collection | `backend/compose.collection.yaml` | `https://localhost:5102` | `https://localhost:5202` |
| Encounters | `backend/compose.encounters.yaml` | `https://localhost:5104` | `https://localhost:5204` |

Each Compose environment starts the real component under test and its dedicated
temporary MySQL database. Collection uses a Catalog stub. Encounters uses
Catalog, Collection, and Players stubs. The Gateway and other real application
microservices are not started.

### Catalog in Bruno GUI

Start Catalog and verify its health endpoint:

```powershell
docker compose -f backend/compose.catalog.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5101/health
```

In Bruno, select `catalog-component` and run the `catalog` folder in request
order. The suite contains 11 requests and checks the 40 monsters (22/12/6),
rarity filtering, club names and metadata, JPEGs for all three rarities, and
400/404 responses. Then stop the environment:

```powershell
docker compose -f backend/compose.catalog.yaml down
```

### Players in Bruno GUI

```powershell
docker compose -f backend/compose.players.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5103/health
```

Select `players-component` and run the `players` folder in order. The suite
contains 23 requests and checks 50/25/0 XP, retries and conflicts, the 125 to
175 XP transition, the next threshold at 300, and cumulative XP. It also checks
invalid inputs and resources, plus replaying an old event without changing the
current profile. Stop the environment:

```powershell
docker compose -f backend/compose.players.yaml down
```

### Collection in Bruno GUI

```powershell
docker compose -f backend/compose.collection.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5102/health
Invoke-RestMethod https://localhost:5202/health
```

Select `collection-component` and run the `collection` folder in order. The
guide currently documents 38 requests. The stub supplies exactly three common
monsters with stats at 100. The cases check initial assignment, idempotency,
Catalog calls, rewards, batched upgrades, retries, maximum values, invalid
input, and Catalog errors, invalid JSON, and timeouts. A Catalog timeout maps
to `502 catalog_unavailable`. Stop the environment:

```powershell
docker compose -f backend/compose.collection.yaml down
```

### Encounters in Bruno GUI

```powershell
docker compose -f backend/compose.encounters.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5104/health
Invoke-RestMethod https://localhost:5204/health
```

Select `encounters-component` and run the `encounters` folder in order. The
suite contains 54 requests. Controlled opponents make wins, draws, and losses
reproducible; cases check teams, ownership, scores, XP, upgrades, history,
snapshots, retries, rewards, dependency failures, and recovery. The stub records
the calls it receives. Stop the environment:

```powershell
docker compose -f backend/compose.encounters.yaml down
```

The GUI sends requests to `localhost` using the `*-component` environments.
Run each folder from its setup requests so variables such as `playerId`,
`ownedId`, and `encounterId` are initialized. Do not reset a stub midway through
a sequence; restart the folder from the beginning instead.

## Running individual component tests with Bruno CLI

This procedure uses the Bruno CLI runner container. You do not install Bruno or
Node on the host. The Compose service `runner`, built from
`backend/tests/bruno-runner/Dockerfile`, contains Bruno CLI, the test collection,
and the custom wrapper that supplies the test token. Docker Compose mounts the
CA bundle and token into that container. The runner uses `*-docker` environments
and internal Docker DNS names rather than the host's `localhost` addresses.

The component runner image is built by the commands below. The separate
`run_component_tests.ps1` and `.sh` scripts do the same build automatically for
each suite, so the build command is not a prerequisite when using those scripts.

### Catalog with Bruno CLI in Docker

```powershell
docker compose -f backend/compose.catalog.yaml --profile tests build
docker compose -f backend/compose.catalog.yaml up -d --wait --wait-timeout 180
docker compose -f backend/compose.catalog.yaml --profile tests run --rm --no-deps runner
$LASTEXITCODE
docker compose -f backend/compose.catalog.yaml down
```

Expected: 11 requests pass and `$LASTEXITCODE` is `0`. The suite covers the
Catalog behavior listed in the GUI section above.

### Players with Bruno CLI in Docker

```powershell
docker compose -f backend/compose.players.yaml --profile tests build
docker compose -f backend/compose.players.yaml up -d --wait --wait-timeout 180
docker compose -f backend/compose.players.yaml --profile tests run --rm --no-deps runner
$LASTEXITCODE
docker compose -f backend/compose.players.yaml down
```

Expected: 23 requests pass and `$LASTEXITCODE` is `0`. A new test player ID is
created on each run. The suite covers XP awards, retries, threshold crossings,
and validation as described above.

### Collection with Bruno CLI in Docker

```powershell
docker compose -f backend/compose.collection.yaml --profile tests build
docker compose -f backend/compose.collection.yaml up -d --wait --wait-timeout 180
docker compose -f backend/compose.collection.yaml --profile tests run --rm --no-deps runner
$LASTEXITCODE
docker compose -f backend/compose.collection.yaml down
```

Expected: 38 requests pass and `$LASTEXITCODE` is `0`. The suite includes
initial assignment, batched upgrade behavior, idempotency, invalid input, and
Catalog dependency failures.

### Encounters with Bruno CLI in Docker

```powershell
docker compose -f backend/compose.encounters.yaml --profile tests build
docker compose -f backend/compose.encounters.yaml up -d --wait --wait-timeout 180
docker compose -f backend/compose.encounters.yaml --profile tests run --rm --no-deps runner
$LASTEXITCODE
docker compose -f backend/compose.encounters.yaml down
```

Expected: 54 requests pass and `$LASTEXITCODE` is `0`. For recovery, a response
is lost after simulated delivery. The encounter must become `202 pending`; a
new encounter and team changes must be rejected with `409`. `/resolve` completes
the same result without choosing another reward or duplicating effects. Initial
timeouts produce `504`; dependency errors produce `502`.

For Linux, use the same `docker compose` commands and check the runner's exit
code with `echo $?` immediately after it finishes. The full Bash script
`backend/tests/run_component_tests.sh` remains the simplest way to run all four
suites on Linux.

## Inspecting the stub manually

With the Encounters environment running, these endpoints show the calls received
by the stub and the simulated state:

```powershell
Invoke-RestMethod https://localhost:5204/__calls | ConvertTo-Json -Depth 12
Invoke-RestMethod https://localhost:5204/__state | ConvertTo-Json -Depth 12
```

Reset the stub and configure a deliberate Catalog error:

```powershell
Invoke-RestMethod https://localhost:5204/__reset -Method Post
$faultBody = @{fault = @{target = 'catalog'; mode = 'error'}} | ConvertTo-Json -Depth 4
Invoke-RestMethod https://localhost:5204/__configure -Method Post -ContentType application/json -Body $faultBody
```

Restore normal responses:

```powershell
Invoke-RestMethod https://localhost:5204/__configure -Method Post -ContentType application/json -Body '{"fault":null}'
```

For Collection, the stub is on port `5202`. The stub's state is separate from
the real component database.

## If a request is marked red

Read the case name and compare expected and actual results. Deliberate HTTP
400/404/409, 502/504, and 202 responses count as successes when that is what the
case expects. For Docker CLI runs, `$LASTEXITCODE` must be `0`; any other value
indicates that the suite failed.

Example: read the Encounters and stub logs:

```powershell
docker compose -f backend/compose.encounters.yaml logs --tail 100 service dependencies database
```

For Catalog or Players, omit `dependencies`. If a port is already in use, check
`docker ps` before starting another environment. The test databases are
temporary; stopping the test Compose project does not require deleting or
resetting the regular backend volumes.

## Export, maintenance, and TLS probe

`docs/tests/component.postman_collection.json` is the Postman-compatible export
of the same requests and expectations. Bruno is the reference collection.
`backend/tests/generate_bruno.py` keeps the YAML requests and Postman export
aligned; it is not needed to run tests. After changing case definitions, run:

```powershell
python -B backend/tests/generate_bruno.py
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

The request files document their purpose, recipient, expected status, and
assertions. The observed runner results are recorded in
`docs/tests/ESITI_Bruno_CLI.md`.

To explicitly verify TLS while a component is running, run from the project
root and select the URL of the active service:

```powershell
python backend/tests/tls_probe.py https://localhost:5101/health --ca backend/secrets/ca-bundle.pem
```

The probe checks that the trusted certificate works and that requests fail when
the CA is missing or the hostname does not match. Use port `5102`, `5103`, or
`5104` for Collection, Players, or Encounters respectively.
