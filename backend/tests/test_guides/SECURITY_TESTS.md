# API security tests with Bruno

## Description of the test suite

The suite sends 28 HTTPS requests through the real Gateway, with Auth handling
registration and login. Bruno checks response status codes and bodies to verify
password rules, token validation, access to player data, and rejection of
invalid input. For example, a player can read their own profile, while a
request for another player's profile must return `403 Forbidden`.

Run`backend/tests/run_security_tests.ps1` on Windows or
`backend/tests/run_security_tests.sh` on Linux to prepare the environment and
execute the suite automatically with Bruno CLI in Docker. For a manual run,
prepare the security test environment and run the `security` folder from the
Bruno GUI or with Bruno CLI in the Docker runner. **See next sections for more.**

**Do not run the requests separately.** The registration and login requests
create the account and tokens that later requests use. Therefore, requests should be run in order. Tha's why it is recommended to run directly the `security` folder from the Bruno GUI or with Bruno CLI in the Docker runner.


## Full test run

Run the commands from the `lab_project` root directory.
Docker Desktop must be running.

On Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
docker version
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1
```

The first command generates certificates and secrets if they do not already
exist. The second must show both Client and Server. The third starts the full suite.


On Linux:

```bash
bash scripts/make-secrets.sh
docker version
bash backend/tests/run_security_tests.sh
```
  
The script run_security_tests.* creates the isolated Docker environment `monster-tamers-access-tests`,
builds the images, starts the services and temporary databases, creates the test
technical account, and runs Bruno CLI. Requests pass through the real Gateway
and Auth microservice over HTTPS; Bruno uses the CA bundle mounted in the
container and verifies the certificates. The Bruno GUI is not required.

The suite uses a temporary MySQL database and does not modify volumes or data
from the regular `monster-tamers-project`. At the end, the script removes the test
environment and its volumes, including after a failure. On success it prints
`Tutte le prove Bruno di sicurezza sono passate.`; a failure stops the suite and
displays the Auth and Gateway logs. Failed requests and assertions appear in the
terminal output.


## Test coverage and expected results

Paths are relative to the Gateway.
`{id}` stands for the player ID saved during the corresponding login or registration.
An expected error response counts as a pass when it matches the assertion.

| Request | What it tests | Expected result |
|---|---|---|
| [01.yml](../bruno/security/01.yml) `POST /register` | Register a new player with a unique test username. | `201 Created`. |
| [02.yml](../bruno/security/02.yml) `POST /token` | Log in as that player using the OAuth2 password grant. | `200 OK`. Bruno saves the access token and player ID for later requests. |
| [03.yml](../bruno/security/03.yml) `GET /api/v1/players/{id}` | Read the player’s own profile with their token. | `200 OK`. |
| [04.yml](../bruno/security/04.yml) `GET /api/v1/players/{id}` | Read the same profile without a token. | `401 Unauthorized`. |
| [05.yml](../bruno/security/05.yml) `GET /api/v1/players/another-player` | Use the player’s valid token to read another profile. | `403 Forbidden`. |
| [06.yml](../bruno/security/06.yml) `POST /token` | Log in with the wrong password. | `401 Unauthorized`. |
| [07.yml](../bruno/security/07.yml) `POST /token` | Request a token with only the `catalog:read` scope. | `200 OK`. Bruno saves the limited token. |
| [08.yml](../bruno/security/08.yml) `GET /api/v1/players/{id}` | Read the player’s own profile with the limited token from request 07. | `403 Forbidden`. |
| [09.yml](../bruno/security/09.yml) `GET /api/v1/players/{id}` | Present an unsigned JWT with `alg: none`. | `401 Unauthorized`. |
| [10.yml](../bruno/security/10.yml) `GET /api/v1/players/{id}` | Present a signed but expired JWT from the `expired-token` fixture. | `401 Unauthorized`. |
| [11.yml](../bruno/security/11.yml) `PUT /api/v1/players/{id}/team` | Submit a team update containing a `NaN` value. | `400 Bad Request`. |
| [12.yml](../bruno/security/12.yml) `PUT /api/v1/players/{id}/team` | Submit a team update containing a numeric exponent that evaluates to infinity. | `400 Bad Request`. |
| [13.yml](../bruno/security/13.yml) `PUT /api/v1/players/{id}/team` | Submit a team update containing a null character in a string. | `400 Bad Request`. |
| [14.yml](../bruno/security/14.yml) `PUT /api/v1/players/{id}/team` | Submit a team update containing duplicate JSON keys. | `400 Bad Request`. |
| [15.yml](../bruno/security/15.yml) `PUT /api/v1/players/{id}/team` | Submit a team update containing a body exceeding the size limit. | `413 Content Too Large`. |
| [16.yml](../bruno/security/16.yml) `POST /register` | Request the `admin` role during player registration. | `400 Bad Request`. |
| [17.yml](../bruno/security/17.yml) `POST /register` | Submit a password shorter than 15 characters. | `400` with `invalid_request` and a nonempty error message. |
| [18.yml](../bruno/security/18.yml) `POST /register` | Submit a password longer than 128 characters. | `400` with `invalid_request` and a nonempty error message. |
| [19.yml](../bruno/security/19.yml) `POST /register` | Submit a blocklisted password. | `400` with `invalid_request` and a nonempty error message. |
| [20.yml](../bruno/security/20.yml) `POST /register` | Submit a repetitive password. | `400` with `invalid_request` and a nonempty error message. |
| [21.yml](../bruno/security/21.yml) `POST /register` | Submit a password containing a tab. | `400` with `invalid_request` and a nonempty error message. |
| [22.yml](../bruno/security/22.yml) `POST /register` | Submit a boolean as the password. | `400` with `invalid_request` and a nonempty error message. |
| [23.yml](../bruno/security/23.yml) `POST /register` | Use the username as the password. | `400` with `invalid_request`. |
| [24.yml](../bruno/security/24.yml) `POST /register` | Register with a 15-character passphrase containing spaces. | `201` with `registered` set to `true`. Bruno saves the player ID. |
| [25.yml](../bruno/security/25.yml) `POST /token` | Log in with the same passphrase, including its spaces. | `200` with the registered player ID and an access token of type string. |
| [26.yml](../bruno/security/26.yml) `GET /api/v1/players/{id}` | Use the passphrase account’s token to read its newly created profile. | `200` with the same player ID and `0` XP. |
| [27.yml](../bruno/security/27.yml) `GET /api/v1/catalog/monsters/diavolo-di-manchester/image` | Request the monster portrait without a bearer token. | `401 Unauthorized`. |
| [28.yml](../bruno/security/28.yml) `GET /api/v1/catalog/monsters/diavolo-di-manchester/image` | Repeat the portrait request with a valid bearer token. | `200` with `image/jpeg` in `Content-Type` and `Content-Length` greater than 1,000 bytes. |  
  

  FROM NOW ON, FOR THE SAKE OF SEMPLICITY THERE WILL BE ILLUSTRATED ONLY WINDOWS COMMANDS
  

## Running the security suite with the Bruno GUI

### GUI setup

Start Docker and generate the secrets as described in **Full test run**. From the
`lab_project` root, use PowerShell to start the security backend. The first
Compose command clears any previous run of this isolated test project:

```powershell
$securityCompose = @('compose', '-p', 'monster-tamers-access-tests', '-f', 'backend/docker-compose.yml', '-f', 'backend/compose.security.yaml')
& docker @securityCompose down --volumes --remove-orphans
& docker @securityCompose up --build -d --wait --wait-timeout 240
& docker @securityCompose ps
```

In the Bruno desktop application:

1. Open the collection in `backend/tests/bruno`, create a local environment named `security-local` and select it.
2. Create the `gatewayUrl` and set it to `https://localhost:5400`, the Gateway address published by the security test project.
3. Set `expiredToken` as a secret variable. Copy its value from the file `backend/secrets/expired-token` and then paste it without the `Bearer` prefix. Request 10 uses this fixture to check that an expired token is rejected.
4. In Bruno's certificate preferences, enable TLS certificate verification and add `backend/secrets/ca-bundle.pem` as a trusted CA.
5. Run the security folder to run all 28 requests in order.

Expected results: all 28 requests pass. 

When finished, remove the security test environment in the same PowerShell window:

```powershell
& docker @securityCompose down --volumes --remove-orphans
```

  
## Running the security suite with Bruno CLI in Docker

This procedure uses the Compose `runner` container. From the project root,
with Docker running and secrets generated, run the following in PowerShell:

```powershell
$securityCompose = @('compose', '-p', 'monster-tamers-access-tests', '-f', 'backend/docker-compose.yml', '-f', 'backend/compose.security.yaml')
& docker @securityCompose down --volumes --remove-orphans
& docker @securityCompose --profile tests build
& docker @securityCompose up -d --wait --wait-timeout 240

# The CLI runner logs in with this technical account at startup.
(Get-Content backend/secrets/test-admin-password -Raw).Trim() | & docker @securityCompose exec -T auth python manage.py security-admin --role admin --player-id security-admin
if ($LASTEXITCODE -ne 0) { throw 'Test administrator provisioning failed' }
```

Then run the security folder:

```powershell
& docker @securityCompose --profile tests run --rm --no-deps runner
$LASTEXITCODE
```

Compose mounts the CA bundle and test secrets. The runner executes the
`security` folder with the `integration-docker` environment and stops at the
first failure (`--bail`).  

Expected results: all 28 requests pass.  

The backend stays available for inspection until you run:

```powershell
& docker @securityCompose down --volumes --remove-orphans
```

## Keeping the environment running and optional decentralized verification

To keep the environment running after a successful suite, use `-KeepRunning`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1 -KeepRunning
```

This also allows you to verify that services continue to validate previously
issued tokens while Auth is stopped:

```powershell
.\.venv-tests\Scripts\python.exe backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down --volumes --remove-orphans
```

The first optional command requires the test project's Python dependencies,
including `requests`; the second stops and removes only the security test
environment. If `-KeepRunning` is not used, the runner already performs cleanup.


## How this differs from the other checks

- Security unit tests are in `backend/tests/unit/test_security.py` and run with the other unit tests under pytest.

- Component and integration tests mainly check functional flows. They use HTTPS and valid tokens, but do not replace this suite of negative requests.

- Checks for untrusted certificates and incorrect hostnames are described in the integration test guide, in the TLS test section.


Cases 17–28 can be regenerated with:

```powershell
python -B backend/tests/generate_password_policy_bruno.py
```

Administrative credentials remain random 64-character values. The new passphrase
fixtures are public test data, not player accounts.
