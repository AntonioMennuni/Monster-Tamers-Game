# Security verification

## Bandit, Docker Scout and Trivy — 13 December 2026

### Static analysis with Bandit

Bandit 1.9.4 running on Python 3.14.2 analyzed **5,274 lines of code**
in `backend/` and `scripts/`, including tests. It read every file and skipped
14 individual checks through `# nosec` comments that specify the rule ID.
No entire lines were excluded.

| Run | High | Medium | Low | Checks skipped |
|---|---:|---:|---:|---:|
| With project exclusions | 0 | 0 | 356 | 14 |
| With `--ignore-nosec` | 0 | 14 | 356 | 0 |

The pipeline threshold is **Medium**. The first run passes because all
findings have Low severity. *Confidence* describes how certain Bandit is
about a finding. Of the 356 findings, 343 had high confidence and 13 had
medium confidence.

The second run identified the excluded Medium findings for review.

| Rule | Occurrences | Context and rationale |
|---|---:|---|
| B104 | 7 | The six Python services and the test stub listen on `0.0.0.0` to receive requests from other containers. Compose networks and published ports determine service reachability. |
| B310 | 5 | Calls to `urlopen()` in the TLS probe and in integration and load test setup use predefined HTTPS URLs or validate them before sending the request. |
| B314 | 2 | Catalog unit tests use `ElementTree.fromstring()` to read SVGs generated locally by the tests. |

To reproduce both runs, execute the following commands in PowerShell from the
project root. The second command returns a nonzero exit code because of the
14 Medium findings.

```powershell
py -m bandit -r backend scripts --severity-level medium
py -m bandit -r backend scripts --severity-level medium --ignore-nosec
```

### Runtime images scanned with Docker Scout

Docker Scout 1.28.0 reported **0 Critical and 0 High vulnerabilities in each
of the eight images**. All eight meet the project threshold. The figures come
from the `Target` row of `docker scout quickview` for each local image.
The five MySQL containers share one image, counted once.

| Image | Short ID | Critical | High | Medium | Low |
|---|---|---:|---:|---:|---:|
| `monster-tamers-clubs-api-gateway:latest` | `f4e4824997eb` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-auth:latest` | `6dd881b36e90` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-players:latest` | `44f171b2cd7a` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-us06-collection:latest` | `46f339e2024c` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-us10-catalog:latest` | `6359ca8582a6` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-us14-encounters:latest` | `c12625976a17` | 0 | 0 | 5 | 1 |
| `monster-tamers-frontend:latest` | `0bdc72ae602d` | 0 | 0 | 0 | 0 |
| `monster-tamers-mysql:26.10.0.1` | `cc15a3ffb7d7` | 0 | 0 | 0 | 0 |

Before remediation, Scout reported 7 High findings per Python service,
8 High for the frontend and 4 Critical and 32 High for MySQL. The team rebuilt
the Python and Apache images on Alpine 3.25 with updated BusyBox and musl
packages. The MySQL build also updated `zstd` and `libzstd`. Its two-stage
build copies the patched filesystem into the final image, excluding the
layers that contained the removed `gosu` binary.

To repeat the scan, start Docker Desktop, sign in to Docker Scout, build the
images with the tags in the table and run this PowerShell block.

```powershell
$images = @(
    'monster-tamers-clubs-api-gateway:latest'
    'monster-tamers-clubs-auth:latest'
    'monster-tamers-clubs-players:latest'
    'monster-tamers-clubs-us06-collection:latest'
    'monster-tamers-clubs-us10-catalog:latest'
    'monster-tamers-clubs-us14-encounters:latest'
    'monster-tamers-frontend:latest'
    'monster-tamers-mysql:26.10.0.1'
)
foreach ($image in $images) {
    docker scout quickview $image
    if ($LASTEXITCODE -ne 0) { throw "Scan failed for $image" }
}
```

Check for `0C` and `0H` in every `Target` row. The script checks the exit code
only for execution errors. Image IDs distinguish builds that share a tag.
Results may also change when security advisories are updated.

### Trivy on GitHub Actions

All five Trivy jobs passed on [PR #44, commit `c8a7a9e`](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49139395491)
and after the merge into [`main`, commit `45193aa`](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957).
The [`trivy-source-analysis` job](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812471)
passed the checks for secrets in source files and configuration errors.

The other four jobs scanned **15 images built in CI**. Trivy reported
**0 High and 0 Critical vulnerabilities**. All images also passed the
separate check for embedded secrets.

| Job on `main` | Images scanned | Count | High | Critical |
|---|---|---:|---:|---:|
| [Backend](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812597) | Gateway, Auth, Players, Collection, Catalog and Encounters | 6 | 0 | 0 |
| [Frontend](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812428) | Apache frontend and JavaScript analysis | 2 | 0 | 0 |
| [Database](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812585) | `monster-tamers-mysql:26.10.0.1`, shared by the five databases | 1 | 0 | 0 |
| [Test tools](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812598) | Bruno, Locust, load and integration test setup, dependency stub and secret generator | 6 | 0 | 0 |

In addition to the eight runtime images scanned locally with Docker Scout,
CI covers the JavaScript analysis image and six supporting images.
The [verification script](../scripts/security-checks.py) applies
`--severity HIGH,CRITICAL` and fails the job even when a finding at either
level has no available fix. Only scheduled and manually triggered
[workflow runs](../.github/workflows/ci.yml) scan images published to the registry.

The [threat model](../THREAT_MODEL.md) and README describe architectural
limitations and residual risks.
