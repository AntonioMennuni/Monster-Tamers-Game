# Locust load test

This guide covers starting, observing, and stopping the load test. Run commands
from the `lab_project` root. PowerShell instructions are for Windows and Bash
instructions are for Linux.

## Scope and profile

Locust simulates players using public REST APIs through the Gateway. It does not
call microservices or databases directly, and the frontend is not started.
Each simulated player has a distinct ID and repeats a cycle: read collection,
catalog, and team; start an encounter; resolve it if pending; then read history
and profile. Each completed cycle uses a new `request_id`. If a response is
uncertain, Locust reuses the same `request_id` or `encounter_id` and does not
start another encounter until the current one completes. It waits 1-3 seconds
between cycles.

`FiveTenThirtyShape` runs three stages:

| Time from start | Concurrent users | Spawn rate |
|---|---:|---:|
| 0-60 seconds | 5 | 1 user/second |
| 60-120 seconds | 10 | 1 user/second |
| 120-180 seconds | 30 | 2 users/second |

Users stay active between stages, so the profile uses 30 distinct players in
total. Locust ends the run after 180 seconds.

## Authentication and fixtures

Each user logs in with its own account and accesses only its own progress. It
requests a new password grant before the JWT expires. Pending encounters resume
with the same ID. Passwords are derived with HMAC from `load-password-key`,
mounted only in preparation and Locust containers. The JSON fixture contains
usernames and player IDs, never passwords or tokens. Login is limited to 120
requests per minute in this environment. On Drive, start from the local copy
described in the main README.

## Files and requirements

- `locustfile.py` defines the gameplay flow and 5/10/30-user stages.
- `prepare_players.py` creates 30 disposable players through the services, registers and logs in through the Gateway, and saves each team using that player's JWT. It does not run SQL.
- `Dockerfile` builds the temporary preparation container.
- `Dockerfile.locust` builds the Locust container and includes the scenario.
- `backend/compose.load.yaml` adds preparation and Locust services with temporary databases separate from the regular project.
- Docker volumes `load-fixtures` and `load-results` share fixture IDs and reports.

Requirements: Docker Desktop with the Linux engine, Docker Compose 2.24.4 or
later (`!reset` and `!override` are used), and an Internet connection on the
first run to download Locust and build project images.

## Start the complete test

The isolated Compose project is `monster-tamers-load`.

### Windows

Generate secrets if needed:

```powershell
.\scripts\make-secrets.ps1
```

Locust and preparation verify TLS with the Compose-mounted CA bundle.

1. Remove a previous load-test stack and its temporary volumes:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
   ```

   This removes disposable databases, reports, and fixtures for this project,
   not persistent volumes or data from `monster-tamers-project`.

2. Build and start the isolated stack:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
   ```

   Compose starts five temporary MySQL databases, the microservices, Gateway,
   and `prepare-load`. Preparation creates 30 profiles, collections, and teams,
   then writes IDs to `/fixtures/players.json`. Locust starts only after
   preparation exits with code 0 and reads the shared fixture file.

3. Check status and logs:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
   ```

   Preparation should log `Prepared 30 players` and exit with code 0. Locust
   should be `Up`; Gateway and application services should be healthy.

### Linux

Generate secrets on the first run, then remove any previous test stack:

```bash
bash scripts/make-secrets.sh
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Start the stack and inspect status and logs using the same Compose project:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
```

Preparation should log `Prepared 30 players` and exit with code 0. Locust should
be `Up`, and Gateway and application services should be healthy. Open
`http://localhost:8089` and press **Start**.

## Run from the Locust page

Open [http://localhost:8089](http://localhost:8089). The port is published only
on `127.0.0.1`. Press **Start**. Manual user-count and spawn-rate fields are
disabled because `FiveTenThirtyShape` configures them. One run progresses from
5 to 10 and then 30 users; three separate tests are unnecessary.

The test Gateway is also available at [https://localhost:5301](https://localhost:5301).
Locust reaches it on the Docker network at `https://api-gateway:8000`.

## Read results

- **Users:** active simulated users; the graph should show stages 5, 10, and 30.
- **RPS:** aggregate HTTP requests per second. Each cycle includes multiple requests, so RPS is normally greater than the user count.
- **Requests:** counts by endpoint and in total, useful for comparing stage volume.
- **Failures:** unexpected status, non-JSON response, connection error, or incomplete/inconsistent gameplay result. `202 pending` is a valid HTTP response but an incomplete Locust cycle; Locust records an application failure, keeps the encounter ID, and retries the same encounter. A nonzero count may indicate a fault or pending encounters; inspect the Failures table and service logs.
- **Response time:** request duration. The median is the central request; p95 and p99 show the time within which 95% and 99% of requests complete. A few slow requests can skew the mean.

Compare user count, RPS, failures, and response percentiles after each stage
stabilizes. Higher RPS means more requests were processed but does not prove low
latency or error-free responses. Results depend on the machine running Docker
and are not a universal capacity measurement.

## Save reports

Copy reports from the Docker volume before removing the stack:

```powershell
New-Item -ItemType Directory -Force backend/tests/load/results | Out-Null
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
```

`backend/tests/load/results/` contains `report.html` and `locust_*.csv`. Open
`report.html` to view the summary, charts, and request details. Generated files
in this directory are excluded from the repository.

On Linux:

```bash
mkdir -p backend/tests/load/results
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
```

## Stop and rerun

After saving reports, stop the stack and remove its temporary data:

```powershell
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Use the same command on Linux. A fresh run needs empty databases because
preparation reuses test IDs.

## Troubleshooting

- If Locust does not start, check `prepare-load`; a nonzero exit prevents Locust from starting.
- If preparation does not create players, check Gateway/service reachability and inspect `docker compose ... logs --no-color prepare-load`.
- If Locust cannot find `players.json`, confirm preparation completed and both services use the `load-fixtures` volume.
- If the page still shows zero users, press **Start**. The container can be running before a test is launched from the UI.
- If a port is occupied, stop the other container using it or free port `8089` or `5301`, then recreate the load-test stack.
