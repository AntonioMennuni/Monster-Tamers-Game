# Security analysis of source code, dependencies, and Docker images

[`security-checks.py`](../../../scripts/security-checks.py) answers two questions. Does the source tree contain risky code, vulnerable dependencies, exposed secrets, or unsafe configuration? Do the images built from that tree contain secrets or known vulnerabilities? Run `--code` for the first question and `--images` for the second. To verify how the running API handles a request, such as a profile request with an expired token, see the [Bruno API security tests](SECURITY_TESTS.md).  

Run the commands from the `lab_project` root directory.

## Run the checks locally

Start in the project root with Git, Python 3.12 (the CI version), and Docker with the Compose plugin available. Both modes use Linux containers. Even the source checks build and run containers for JavaScript analysis and Trivy. Allow access to the package and image registries and vulnerability databases. On a fresh checkout, generate the project secrets running the file scripts/make-secrets.*

Create the virtual environment once, or reuse an existing `.venv-tests`. Install the pinned security tools before the first run and whenever their requirements change:

**Windows (PowerShell)**

```powershell
python -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r backend/tests/requirements-security.txt
.\.venv-tests\Scripts\python.exe scripts/security-checks.py --code
.\.venv-tests\Scripts\python.exe scripts/security-checks.py --images
```

**Linux/macOS**

```sh
python3 -m venv .venv-tests
.venv-tests/bin/python -m pip install -r backend/tests/requirements-security.txt
.venv-tests/bin/python scripts/security-checks.py --code
.venv-tests/bin/python scripts/security-checks.py --images
```

Each mode can run independently. A successful invocation prints `Security checks passed` and exits with code `0`. A failed command stops that invocation. The script writes the available reports to `security-reports/` in the project root. Git ignores this directory.

## Source and dependency checks (`--code`)

| Check | What it examines | Where to look |
|---|---|---|
| Git index | Checks whether Git tracks any files under `backend/secrets/`, including files added by force despite the ignore rule. | Console message |
| Bandit | Scans Python in `backend/` and `scripts/` for risky coding patterns of medium severity or higher. | `bandit.json` |
| pip-audit | Resolves and audits the Python requirements for Gateway, Auth, Players, Collection, Catalog, Encounters, and the unit, security, and load test tools. | `pip-audit-0.json` through `pip-audit-8.json`, in that order. The log shows the requirements path for each invocation. |
| ESLint | Checks the frontend JavaScript and the Bruno runner wrapper against the project's lint rules. | `eslint.txt` and `eslint-runner.txt` |
| npm audit | Audits the dependency trees of the frontend analysis tool and Bruno runner during their Docker builds. | Build log on audit failure. After successful builds, the script copies `npm-audit.json` and `npm-audit-bruno.json` out of the images. |
| Trivy filesystem and configuration scans | Searches source files for recognizable secrets using the project secret rules, then checks supported configuration files for HIGH or CRITICAL misconfigurations. | `secrets.json` and `configuration.json` |

## Image checks (`--images`)

The script builds the images declared by the backend Compose project, including MySQL, and adds the frontend, JavaScript analysis tool, Bruno runner, Locust, the load and integration preparers, the dependency stub, and the secrets helper. It scans each built image in two steps:

1. **Embedded secrets.** Trivy examines the image contents using the project's [secret rules](../../../trivy-secret.yaml). For example, a Bruno environment file copied into the runner image can contain a locally saved bearer token. A finding fails the check. The script discards this scanner output so matched values stay out of logs and artifacts.
2. **Package vulnerabilities.** Trivy checks the operating system and application packages it recognizes in the image. Any HIGH or CRITICAL finding fails the check, including a finding for which no fixed version is available. The JSON report identifies the affected image, package, installed version, advisory, and fixed version when known.

## Find the result in GitHub Actions

Open the workflow run for the commit you want to inspect. The [CI workflow](../../../.github/workflows/ci.yml) runs the two modes in independent jobs.

| Job | Analysis step | Downloadable artifact |
|---|---|---|
| `tests-and-code` | `Static, dependency, JavaScript, secret and configuration analysis` | `security-code-reports` |
| `images` | `Build and scan every shipped image (backend and frontend), including test tools` | `security-image-reports` |

Start with the **failed step's log** to identify the last tool, requirements file, or image. Then open the corresponding artifact on the run summary. Each job attempts to upload the reports already produced even after a failure. Pytest and Bruno results appear in their own step logs.

For an image failure, check which scan ran last. If the run stopped during the embedded-secret check, the log names the image and the vulnerability scan for that image has yet to run. If it stopped during the vulnerability scan, open the relevant `image-<index>.json` and check its `ArtifactName` and `Results`. The script writes `images-summary.json` only after all images pass.

Scheduled and manually triggered workflows can also scan deployed registry images when the repository variable `DEPLOYED_IMAGES` lists their immutable digests. Their vulnerability reports appear as `release-<index>.json`.

## Optional comparison with Docker Scout

With Docker Scout available and a Docker account signed in, you can compare findings for the same locally built image:

```
docker scout cves --only-severity critical,high monster-tamers-mysql:8.4.13
docker scout recommendations monster-tamers-mysql:8.4.13
```

Scout uses its own vulnerability database. The automated image check uses Trivy to determine the CI result.
