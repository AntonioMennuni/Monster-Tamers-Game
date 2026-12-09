# API security tests with Bruno

This guide describes the Bruno suite started by
`backend/tests/run_security_tests.ps1` or `backend/tests/run_security_tests.sh`. It checks API security behavior through the real Gateway and Auth services; it is not the component test suite or the functional integration test suite.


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

The script creates the isolated Docker environment `monster-tamers-access-tests`,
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


## Test cases

The `backend/tests/bruno/security/` folder contains 28 requests, run in order.
They check:

1. registration of a test account and OAuth2 password grant login;
2. a player accessing their own profile;
3. rejection of a request without a token (`401`) and access to another player's profile (`403`);
4. rejection of an incorrect password and use of an insufficient scope (`403`);
5. rejection of tokens using the `none` algorithm or an expired token (`401`);
6. rejection of hostile or ambiguous JSON input: `NaN`, exponents that would produce `Infinity`, NULL characters, duplicate keys, and bodies over the size limit;
7. rejection of an attempt to assign oneself the `admin` role during registration;
8. the 15–128 character policy: short, too long, common, repetitive, username-matching passwords, and invalid types;
9. registration and login with a 15-character passphrase containing no digits, uppercase letters, or symbols, followed by profile provisioning;
10. JPEG access through the Gateway: rejected without a bearer token and available with a valid token.

The first requests prepare accounts and temporary tokens used by later cases; do
not run individual files out of order. The expired token is a signed fixture
provided by the local `expired-token` secret.


## Keeping the environment running and optional decentralized verification

To keep the environment running after a successful suite, use `-KeepRunning`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1 -KeepRunning
```

With Bash, use `--keep-running`:

```bash
bash backend/tests/run_security_tests.sh --keep-running
```

This also allows you to verify that services continue to validate previously
issued tokens while Auth is stopped:

```powershell
.\.venv-tests\Scripts\python.exe backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down --volumes --remove-orphans
```

On Linux, use the virtual environment's Python after installing the dependencies:

```bash
.venv-tests/bin/python backend/tests/verify-decentralized.py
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
