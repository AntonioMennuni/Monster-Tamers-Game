# Security analysis of source code, dependencies, and Docker images

All the analysis discussed here use the script [`security-checks.py`](../../../scripts/security-checks.py) that features several available options.  

[`security-checks.py`](../../../scripts/security-checks.py) answers two questions. Does the source tree contain risky code, vulnerable dependencies, exposed secrets, or unsafe configuration? Do the images built from that tree contain secrets or known vulnerabilities? Run `--code` for the first question and `--images` for the second. To verify how the running API handles a request, such as a profile request with an expired token, see the [Bruno API security tests](SECURITY_TESTS.md).  

Run the commands from the `lab_project` root directory.

## Run the checks locally

Use Python 3.12 and Git. The JavaScript, Trivy and Docker image checks require Docker running Linux containers. Backend and database builds also use Docker Compose. The Python-only checks can run with Docker stopped. Allow access to the package and image registries and vulnerability databases used by the selected checks.

**1. Run the full analysis**
The full analysis creates the virtual environment once, or reuses an existing `.venv-tests`, installs the pinned security tools before the first run and whenever their requirements change and then executes the analysis:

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

**2. Choose which checks to run**

The script can be run without arguments to check the source tree and dependencies first, then build and scan all Docker images. It can be run with `--code` or `--images` to run just one of the check groups. Finally, it can be run with several other options the specifically select the analysis to be executed (see below). Use `--help` to list the available options.

**2.1 Source and dependency options**

These options are automatically executed when using the `--code` option.

| Option | Checks performed |
|---|---|
| `--python-static` | Run Bandit on Python code in `backend/` and `scripts/`. |
| `--python-dependencies` | Run pip-audit on the Python requirements for the application services and test tools, including indirect dependencies. |
| `--javascript` | Run ESLint and npm audit for the frontend and the Bruno runner. |
| `--trivy-source` | Check whether Git tracks files under `backend/secrets/`, then use Trivy to scan the repository for secrets and configuration issues. |

You can combine source options in one command. For example, run both Python checks from the project root.

**Windows (PowerShell)**

```powershell
.\.venv-tests\Scripts\python.exe scripts/security-checks.py --python-static --python-dependencies
```

**Linux/macOS**

```sh
.venv-tests/bin/python scripts/security-checks.py --python-static --python-dependencies
```

**2.2 Docker image options**  

These options are automatically executed when using the `--images` option. 
Each option builds the selected images and scans them for embedded secrets and known vulnerabilities. Choose at most one image option per invocation, including `--images`. To scan two specific categories, run the script twice.

| Option | Images selected |
|---|---|
| `--images-backend` | Application services discovered in `backend/docker-compose.yml`. Services whose names start with `mysql-` belong to the database group. |
| `--images-database` | Images used by the `mysql-*` services. The five databases share one image tag, so the script builds and scans it once. |
| `--images-frontend` | The web frontend and the JavaScript analysis image. |
| `--images-test-tools` | Bruno runner, Locust, load and integration data preparers, dependency stub and secrets helper. |

You can combine source checks with one image option. For example, after a frontend change, run the JavaScript checks and then scan the frontend images.

**Windows (PowerShell)**

```powershell
.\.venv-tests\Scripts\python.exe scripts/security-checks.py --javascript --images-frontend
```

**Linux/macOS**

```sh
.venv-tests/bin/python scripts/security-checks.py --javascript --images-frontend
```

Image report numbering starts at `image-0.json` on each invocation. Copy the reports you want to keep before running another category, since the next scan can overwrite them.


### The following tables summarize the checks discussed before 

## Source and dependency checks (`security-checks.py --code`)

| Tool used | What it examines | Where to look |
|---|---|---|
| Git index | Checks whether Git tracks any files under `backend/secrets/`, including files added by force despite the ignore rule. | Console message |
| Bandit | Scans Python in `backend/` and `scripts/` for risky coding patterns of medium severity or higher. | `bandit.json` |
| pip-audit |Checks Python dependencies for known vulnerabilities, including packages installed indirectly. Covers all backend services and the unit, security, and load test tools. | `pip-audit-0.json` through `pip-audit-8.json`, in that order. The log shows the requirements path for each invocation. |
| ESLint | Checks the frontend JavaScript and the Bruno runner wrapper against the project's lint rules. | `eslint.txt` and `eslint-runner.txt` |
| npm audit | Audits the dependency trees of the frontend analysis tool and Bruno runner during their Docker builds. | Build log on audit failure. After successful builds, the script copies `npm-audit.json` and `npm-audit-bruno.json` out of the images. |
| Trivy | Scans project files for exposed secrets and checks configuration files for HIGH or CRITICAL misconfigurations. | `secrets.json` and `configuration.json` |

## Image checks (`security-checks.py --images`)

The script builds the images declared by the backend Compose project, including MySQL, and adds the frontend, JavaScript analysis tool, Bruno runner, Locust, the load and integration preparers, the dependency stub, and the secrets helper. It scans each built image in two steps:

1. **Embedded secrets.** Trivy examines the image contents using the project's [secret rules](../../../trivy-secret.yaml). For example, a Bruno environment file copied into the runner image can contain a locally saved bearer token. A finding fails the check. The script discards this scanner output so matched values stay out of logs and artifacts.
2. **Package vulnerabilities.** Trivy checks the operating system and application packages it recognizes in the image. Any HIGH or CRITICAL finding fails the check, including a finding for which no fixed version is available. The JSON report identifies the affected image, package, installed version, advisory, and fixed version when known.
