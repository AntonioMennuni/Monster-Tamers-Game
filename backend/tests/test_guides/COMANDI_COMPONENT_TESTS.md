# Component test commands and procedure

Run commands from the `lab_project` root. This guide covers Bruno component
tests. For unit and real-service integration tests, see
[COMANDI_UNIT_TESTS.md](COMANDI_UNIT_TESTS.md) and
[COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md).

## Run all components

Docker Desktop with the Linux engine must be running.

### Windows

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
```

### Linux

```bash
bash scripts/make-secrets.sh
bash backend/tests/run_component_tests.sh
```

Both runners execute the same four components in isolated Compose environments.
They read the offline token from the secrets automatically. The token uses a
dedicated test key that production services do not accept. Auth is not started;
each component verifies the token locally. The token expires after two hours;
regenerate it with the secrets script for your OS.

## Bruno GUI

Set the selected environment's **accessToken** variable to the contents of
`backend/secrets/component-token` (one line, without a `Bearer` prefix). Keep the
token only in the local environment, not in the repository or screenshots.
Import `backend/secrets/ca-bundle.pem` as a trusted CA in Bruno's settings and
leave TLS verification enabled.

## Prepare the components

Start Docker Desktop with the Linux engine and verify it:

```powershell
docker version
```

Both Client and Server should be listed. The regular backend and frontend are
not required: component projects, names, ports, and databases are isolated.

Create certificates once from the project root and trust the self-signed
certificates needed for manual PowerShell requests:

```powershell
.\scripts\make-secrets.ps1
Get-ChildItem .\backend\secrets -Filter server.crt -Recurse | ForEach-Object {
  Import-Certificate -FilePath $_.FullName -CertStoreLocation Cert:\CurrentUser\Root
}
```

The second command imports public certificates into the current Windows profile.
Bruno CLI in the container uses the CA bundle mounted by Compose.

| Component | Compose file | Real service | Controllable stub |
|---|---|---|---|
| Catalog | `backend/compose.catalog.yaml` | `https://localhost:5101` | None |
| Players | `backend/compose.players.yaml` | `https://localhost:5103` | None |
| Collection | `backend/compose.collection.yaml` | `https://localhost:5102` | `https://localhost:5202` |
| Encounters | `backend/compose.encounters.yaml` | `https://localhost:5104` | `https://localhost:5204` |

Each environment starts only the component under test and its temporary MySQL
database. Collection uses a Catalog stub; Encounters uses Catalog, Collection,
and Players stubs. The component database is real, dedicated, and temporary
(`tmpfs`); no regular backend volumes, Gateway, or other real application
services are started.

## Build the Bruno runner once

The runner contains Bruno CLI 4.3.0, system CA certificates, and the same YAML
requests used by the GUI. Node and Bruno CLI are not required on the host.

```powershell
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

Requests are included in the image without a Google Drive bind mount. Rebuild
the runner after changing collection files.

## Run a component

For each Compose file, use `up --build -d --wait --wait-timeout 180`, run its
health endpoint and Bruno runner, inspect `$LASTEXITCODE`, then run `down`.
The service URLs are Catalog `https://localhost:5101`, Players
`https://localhost:5103`, Collection `https://localhost:5102`, and Encounters
`https://localhost:5104`; stub URLs are `5202` for Collection and `5204` for
Encounters.

Expected passing request counts are Catalog 11, Players 23, Collection 35, and
Encounters 54. Checks cover the 40-monster catalog and JPEGs; player XP and
threshold replays; Collection idempotency, upgrades, rewards and dependency
failures; and Encounters matchmaking, snapshots, retries, and recovery. The
Collection service maps Catalog timeouts to `502 catalog_unavailable`. Encounters
recovery expects `202 pending`, blocks team edits and new encounters with 409,
and completes the same result without rerolling rewards or duplicating effects.

The four isolated component runners can be started together with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
```

The script stops each environment after its suite. The regular backend can remain
running because test projects and ports are separate.

## Run cases in Bruno GUI

Open `backend/tests/bruno`, start the Compose environment for the component,
select its `*-component` environment, set `accessToken`, and run the matching
folder in numeric order. All requests and assertions should pass. Stop the
component environment afterward. The `*-docker` environments use internal DNS
names for the container runner; GUI environments use localhost.

Runtime variables such as `playerId`, `ownedId`, and `encounterId` are created by
earlier setup requests. Run setup first when repeating an individual request;
stub failure and recovery requests must stay in sequence.

## Inspect a stub

With Encounters running, `https://localhost:5204/__calls` shows received methods,
paths, and bodies; `/__state` shows simulated effects. Use `__reset` and
`__configure` to reset the stub or set a deliberate error. Do not reset it during
a sequence. Use port 5202 for the Collection stub.

## Troubleshooting and maintenance

Deliberate HTTP 400/404/409, 502/504, and 202 responses count as success when the
case expects them. `$LASTEXITCODE` should be `0`. If a port is occupied, check
`docker ps`. Stopping the isolated test project removes its database; no regular
backend volume reset or `down -v` is needed.

`docs/tests/component.postman_collection.json` exports the same requests and
expectations. `backend/tests/generate_bruno.py` keeps YAML and Postman aligned.
Unit test comments explain fixtures and expected results; YAML comments describe
the request, target, and expected status, while JavaScript comments explain
assertions and saved variables.

```powershell
# Run only after changing case definitions:
python -B backend/tests/generate_bruno.py
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

Observed results are recorded in `docs/tests/ESITI_Bruno_CLI.md`. To check TLS
while a component is running, use the appropriate service port:

```powershell
python backend/tests/tls_probe.py https://localhost:5101/health --ca backend/secrets/ca-bundle.pem
```

The probe verifies the trusted CA, then expects rejection with an unknown CA and
a mismatched hostname. Use port `5102`, `5103`, or `5104` for other components.
