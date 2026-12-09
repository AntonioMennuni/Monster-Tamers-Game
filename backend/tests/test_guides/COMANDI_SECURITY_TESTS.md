# Bruno API security test commands

This guide covers the Bruno suite started by
`backend/tests/run_security_tests.ps1` or `backend/tests/run_security_tests.sh`.
It checks API security through the real Gateway and Auth services; it is separate
from component and functional integration tests.

## Run the complete suite

Run commands from the `lab_project` root. Docker Desktop must be running.

### Windows

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
docker version
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1
```

The first command creates certificates and secrets if they do not already exist.
The second should show both Client and Server. The third runs the complete suite.

### Linux

```bash
bash scripts/make-secrets.sh
docker version
bash backend/tests/run_security_tests.sh
```

The runner creates the isolated Docker environment
`monster-tamers-access-tests`, builds images, starts services and temporary
databases, provisions a technical test account, and runs Bruno CLI. Requests go
through the real Gateway and Auth over HTTPS. Bruno uses the CA bundle mounted
inside the container to verify certificates; the Bruno GUI is not required.

The suite uses a temporary MySQL database and does not modify volumes or data in
the regular `monster-tamers-project`. The runner removes its environment and
volumes afterward, including on failure. On success it prints
`All Bruno security checks passed.`; on failure it stops and displays Auth and
Gateway logs. Failed requests and assertions appear in the terminal output.

## Cases covered

`backend/tests/bruno/security/` contains 28 ordered requests. They cover:

1. Registering a test account and OAuth2 password-grant login.
2. A player's access to their own profile.
3. Rejection of requests without a token (`401`) and profile access for another player (`403`).
4. Rejection of a wrong password and an insufficient scope (`403`).
5. Rejection of `none`-algorithm and expired tokens (`401`).
6. Rejection of hostile or ambiguous JSON: `NaN`, exponents that yield `Infinity`, NUL characters, duplicate keys, and oversized bodies.
7. Rejection of attempts to assign oneself the `admin` role during registration.
8. The 15-128 character policy: short, long, common, repeated, username-matching, and invalid passwords.
9. Registration and login with an exactly 15-character passphrase without digits, uppercase letters, or symbols, including profile provisioning.
10. JPEG access through the Gateway: rejected without a bearer token and available with a valid token.

The initial requests create accounts and temporary tokens reused later in the
sequence; do not run individual files out of order. The expired token is the
`expired-token` fixture signed from a local secret.

## Keep the environment and optionally verify decentralization

To keep the environment after a successful run, use `-KeepRunning` on Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1 -KeepRunning
```

With Bash, use `--keep-running`:

```bash
bash backend/tests/run_security_tests.sh --keep-running
```

This also allows verification that services continue validating already-issued
tokens while Auth is stopped:

```powershell
\.venv-tests\Scripts\python.exe backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down --volumes --remove-orphans
```

On Linux, use the virtual environment's Python after installing dependencies:

```bash
.venv-tests/bin/python backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down --volumes --remove-orphans
```

The optional probe requires the test Python dependencies, including `requests`.
The cleanup command removes only the security test environment. Without
`-KeepRunning`, the runner already cleans up automatically.

## How this differs from other checks

- Security unit tests are in `backend/tests/unit/test_security.py` and run with the rest of the pytest suite.
- Component and integration tests focus on functional flows. They use HTTPS and valid tokens, but do not replace these negative security cases.
- Untrusted-certificate and hostname-mismatch checks are described in the TLS section of the integration guide.

Cases 17-28 can be regenerated with:

```powershell
python -B backend/tests/generate_password_policy_bruno.py
```

Administrative credentials remain random 64-character values. The new passphrase
fixtures are public test data, not player accounts.
