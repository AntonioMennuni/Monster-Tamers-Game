# Load test commands, procedure and expected results

This guide explains how to start, monitor, and stop the load tests using Locust. Run the
commands from the `lab_project` root directory. PowerShell procedures for
Windows and Bash procedures for Linux are provided.  
  
## Requirements

- Docker Desktop running with the Linux engine.
- Docker Compose 2.24.4 or later.

## Purpose and scope

Locust simulates players using the public REST APIs through the API Gateway. It
does not send requests directly to microservices or databases during the test.
The frontend is not started.

Each simulated player uses a distinct player ID and repeats the same cycle:
- View their collection
- Browse the catalog
- View their team
- Start an encounter
- View their encounter history
- View their profile  

If the encounter is still pending request resolution, then read history and the profile.  

Each completed
cycle uses a new `request_id` to create a distinct encounter instead of repeating
an already completed idempotent request. If the response is uncertain, Locust
retains the same `request_id` or `encounter_id` and does not start another
encounter until the current one is complete. Locust waits 1–3 seconds between
virtual user action cycles.

`FiveTenThirtyShape` is a Python class defined in
[`backend/tests/load/locustfile.py`](../load/locustfile.py). It extends Locust's
`LoadTestShape` class and sets the target number of concurrent simulated players
and the rate at which they join during each of the three stages.

| Time since start | Concurrent users | Spawn rate |
|---|---:|---:|
| 0–60 seconds | 5 | 1 user/second |
| 60–120 seconds | 10 | 1 user/second |
| 120–180 seconds | 30 | 2 user/second |

Users remain active as the test moves between stages, so the profile uses 30
distinct players in total. Locust stops the test after 180 seconds.


## Which services receive load?

`prepare-load` is a one-off Docker Compose service defined in
[`backend/compose.load.yaml`](../../compose.load.yaml). Its container runs
[`prepare_players.py`](../load/prepare_players.py) to prepare 30 players before
Locust starts. The script sends four requests per player through the
Gateway to register, log in, read the collection, and save a team. Locust
statistics begin when the simulated users start their own sessions.

| Service | During preparation (outside Locust statistics) | During the measured run |
|---|---|---|
| API Gateway | Receives all four HTTPS requests for each player. | Receives every request from Locust, from login to the profile read at the end of a cycle. |
| Auth | Registers the accounts and issues tokens so the preparer can set up each team. | Handles one `POST /token` per virtual user at login. Each user reuses that JWT for every gameplay cycle in the standard run. |
| Catalog (US-10) | Supplies the catalog that Collection uses to select the starter monsters. | Serves the full catalog once per player per cycle and supplies monster data to Encounters during gameplay. |
| Collection (US-06) | Initializes each starter collection and returns its monsters so the preparer can select a team. | Returns each player's collection and applies upgrades or delivers rewards when an encounter calls for them. |
| Players | Creates the player profile during registration. | Supplies profile data, applies encounter XP, and serves the profile read at the end of each completed cycle. |
| Encounters (US-14) | Saves each player's starting team. | Returns the team, processes encounters and pending resolutions, and serves encounter history. |

Locust reports response times as seen by the client. For example, the time for
`POST start encounter` includes the internal service calls that Encounters
waits for before responding.

## Authentication and fixtures

Each virtual user logs in with their own account and accesses only their own progress.
During the standard uninterrupted 180-second test, a virtual user never requests
a second token. Each JWT is valid for 300 seconds, and Locust would repeat the
login only after 285 seconds (15 seconds before expiry).

A pending
encounter is resumed with the same ID, preserving the key for an uncertain
response.

`load-password-key` is a random secret key generated for the load test and stored
in `backend/secrets/load-password-key`. Docker Compose mounts it only in
`prepare-load` and Locust. During registration, `prepare-load` uses this key
and each player's username to derive that player's password with HMAC-SHA256.
At login, Locust uses the same key and username to reproduce the password.
This lets the two containers share only usernames and player IDs in `players.json`.

The login limit is 120 requests per minute in this
environment only. When using Drive, run the test from the local copy described
in the main README.


## Files involved

- `locustfile.py` defines the application cycle and the 5-, 10-, and 30-user stages.
- `prepare_players.py` creates 30 disposable players through the services: it registers each account, logs in with OAuth2 through the Gateway, and saves a team using that player's JWT. It does not execute SQL.
- `Dockerfile` defines the image used by prepare-load to run prepare_players.py before the load test.
- `Dockerfile.locust` builds the Locust container and includes the scenario in the image.
- `backend/compose.load.yaml` adds the preparation and Locust services and uses temporary databases separate from the project databases.
- The `load-fixtures` Docker volume shares player IDs and usernames between the preparer and Locust. Locust writes its reports to the `load-results` Docker volume.


## Full test run

The commands use a separate Compose project named `monster-tamers-load`.

Run the commands from the `lab_project` root directory.
Docker Desktop must be running.

Before the first run, generate the secrets using the command for your platform.

Windows (PowerShell):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
```

Linux (Bash):

```bash
bash scripts/make-secrets.sh
```

Locust and the preparer verify TLS using the CA bundle mounted by Compose.
The following Docker Compose commands are the same on Windows and Linux.

**1. Remove any previous run of the load-test environment and its temporary volumes**

```
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

This removes disposable databases and reports/fixtures associated with
`monster-tamers-load`. It does not remove containers, persistent volumes, or
data belonging to the regular `monster-tamers-project`.

**2. Build and start the isolated stack**

```
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
```

Compose starts the five temporary MySQL databases, the microservices, the
Gateway, and `prepare-load`. The preparer creates the 30 profiles, their
collections, and their teams, then writes the IDs to `/fixtures/players.json`.
Locust starts only if `prepare-load` exits with code 0, and reads that file
from the shared volume.

**3. Check the status and confirm preparation completed**

```
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
```

The preparer log must show `Prepared 30 isolated authenticated players` and the container must be
`Exited (0)`. The Locust container must be `Up`; `api-gateway` and the
application services must be healthy.  

**4. Start the test from the Locust page** open [http://localhost:8089](http://localhost:8089), click **Start** to begin the profile. The fields for manually entering the user count and spawn rate are disabled because `FiveTenThirtyShape` sets them
automatically. You do not need to start three separate tests: one run progresses
from 5 to 10 and then 30 users.

You can also inspect the test API Gateway at
[https://localhost:5301](https://localhost:5301). Locust reaches it on the Docker
network at `https://api-gateway:8000`.  
  

**5. Read the results**
 
Here a specification of the fields the locust GUI shows when starting the test:

- **Users:** simulated users active at that moment. The graph should show the 5-, 10-, and 30-user stages.
- **RPS (requests per second):** total requests sent per second by all users. Each cycle contains multiple requests, so RPS is usually higher than the user count.
- **Requests:** request count per endpoint and overall. Use it to compare traffic volume across stages.
- **Failures:** requests with an unexpected status, non-JSON response, connection error, or incomplete/inconsistent game result.
- **Response time** is measured in milliseconds (ms). For each endpoint and for all requests combined, Locust reports:
  - **Average:** the sum of the recorded response times divided by the number of requests. A few slow requests can raise this value.
  - **Min / Max:** the shortest and longest response times observed, respectively.
  - **Median (p50):** the midpoint of the response times when ordered from fastest to slowest.
  - **p95 / p99:** the times within which approximately 95% and 99% of requests completed, respectively. For example, a p95 of 400 ms means about 95% of requests took 400 ms or less.

To compare stages, consider the user count, RPS, failures, and response-time
metrics together, and wait for each stage's load to stabilize. Higher RPS
means more requests are being processed, but does not by itself show that the
service is responding quickly or without errors. **Results depend on the machine
running Docker and are not a universal measure of system capacity.**


**6. View results in the Locust GUI**

Open [the Locust GUI](http://localhost:8089) to inspect request statistics,
failures, and charts. You can close the browser tab and reopen it while Locust is running. Starting a new test resets the live statistics.


**7. Reset the environment and remove its data**  

When you have finished reviewing the results in the GUI, stop and remove the
stack and its temporary data:  

```  
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans  
```

To rerun the test from scratch, repeat the startup commands for your operating system. Resetting is necessary because preparation recreates the same test IDs and requires clean databases.
