# Run local and CI security checks without suppressing HIGH or CRITICAL vulnerabilities.
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

# Resolve paths from this script so commands work from any current working directory.
ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "security-reports"
TRIVY = "aquasec/trivy:0.76.2"
SERVICES = ["gateway", "auth", "players", "us06", "us10", "us14"]


def run(command, report=None):
    # Preserve command output and propagate failures so an unsuccessful scan cannot pass.
    print("Running: " + " ".join(str(part) for part in command[:5]), flush=True)
    result = subprocess.run([str(part) for part in command], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if report:
        (REPORTS / report).write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        # Commands assembled here contain no credentials or bearer tokens.
        print(result.stderr[-4000:], file=sys.stderr)
        if not report: print(result.stdout[-4000:], file=sys.stderr)
        raise RuntimeError("Security check failed: " + " ".join(str(p) for p in command[:4]))
    return result.stdout


def trivy(arguments, report, mount_source=False):
    # Run the pinned Trivy container with Docker access and a persistent vulnerability cache.
    command = ["docker", "run", "--rm", "-v", "/var/run/docker.sock:/var/run/docker.sock",
               "-v", "monster-tamers-trivy-cache:/root/.cache/"]
    if mount_source or arguments[0] in {"fs", "config"}:
        command += ["-v", str(ROOT) + ":/source:ro"]
    return run([*command, TRIVY, *arguments], report)


def check_secret_directory():
    # .gitignore does not protect files that were force-added to the index.
    if run(["git", "ls-files", "-z", "--", "backend/secrets/"]):
        raise RuntimeError("Generated secret files are tracked by Git")


def python_static():
    run([sys.executable, "-m", "bandit", "-r", "backend", "scripts",
         "--severity-level", "medium", "-f", "json", "-o", REPORTS / "bandit.json", "--quiet"])


def python_dependencies():
    # Audit every service dependency manifest and each dedicated test dependency set.
    requirements = [ROOT / "backend" / s / "requirements.txt" for s in SERVICES]
    requirements += [ROOT / "backend/tests/requirements-unit.txt", ROOT / "backend/tests/requirements-security.txt", ROOT / "backend/tests/load/requirements.txt"]
    for index, requirement in enumerate(requirements):
        run([sys.executable, "-m", "pip_audit", "-r", requirement, "--format", "json", "--progress-spinner", "off", "-o", REPORTS / f"pip-audit-{index}.json"])


def javascript():
    run(["docker", "build", "-f", "frontend/Dockerfile.analysis", "-t", "monster-tamers-js-analysis", "frontend"])
    run(["docker", "run", "--rm", "monster-tamers-js-analysis"], "eslint.txt")
    # Also scan the Node.js coordinator, mounting its source file read-only.
    runner_mount = "type=bind,source=" + str(ROOT / "backend/tests/bruno-runner/run-bruno.cjs") + ",target=/analysis/run-bruno.cjs,readonly"
    run(["docker", "run", "--rm", "--mount", runner_mount, "monster-tamers-js-analysis", "node", "node_modules/eslint/bin/eslint.js", "run-bruno.cjs"], "eslint-runner.txt")
    # npm audit runs during image build; npm is then removed from the final image.
    run(["docker", "run", "--rm", "monster-tamers-js-analysis", "cat", "/analysis/npm-audit.json"], "npm-audit.json")
    # The Bruno runner has its own lockfile, so audit its npm dependencies separately.
    run(["docker", "build", "-f", "backend/tests/bruno-runner/Dockerfile", "-t", "monster-tamers-bruno:4.3.0", "."])
    run(["docker", "run", "--rm", "--entrypoint", "cat", "--workdir", "/opt/bruno", "monster-tamers-bruno:4.3.0", "npm-audit.json"], "npm-audit-bruno.json")


def trivy_source():
    # Exclude generated, local-only, and non-source directories from repository scans.
    skips = ["--skip-dirs", "/source/backend/secrets", "--skip-dirs", "/source/.venv", "--skip-dirs", "/source/.venv-tests",
             "--skip-dirs", "/source/.venv-security", "--skip-dirs", "/source/tmp", "--skip-dirs", "/source/security-reports",
             "--skip-dirs", "/source/.git", "--skip-files", "*.pdf"]
    trivy(["fs", "--quiet", "--scanners", "secret", "--secret-config", "/source/trivy-secret.yaml", "--exit-code", "1", "--format", "json", *skips, "/source"], "secrets.json")
    trivy(["config", "--quiet", "--severity", "HIGH,CRITICAL", "--exit-code", "1", "--format", "json", *skips, "/source"], "configuration.json")


def compose_images(category):
    compose = ["docker", "compose", "-p", "monster-tamers-image-scan", "-f", "backend/docker-compose.yml"]
    config = json.loads(run(compose + ["config", "--format", "json"]))
    selected = {}
    for name, service in config["services"].items():
        # Database services share the mysql- prefix. New application services enter the backend group.
        group = "database" if name.startswith("mysql-") else "backend"
        if category and category != group:
            continue
        # Compose defaults to project-service when the service has no explicit image tag.
        image = service.get("image") or f"{config['name']}-{name}"
        selected.setdefault(image, name)
    if not selected:
        raise RuntimeError(f"No Compose images found for {category}")
    run(compose + ["build", *selected.values()])
    return sorted(selected)


def images(category=None):
    images_to_scan = []
    if category in (None, "backend", "database"):
        images_to_scan.extend(compose_images(category))

    # These images are built outside the main Compose project.
    frontend = [
        ("monster-tamers-js-analysis", "frontend", "frontend/Dockerfile.analysis"),
        ("monster-tamers-frontend:scan", "frontend", "frontend/Dockerfile"),
    ]
    test_tools = [
        ("monster-tamers-bruno:4.3.0", ".", "backend/tests/bruno-runner/Dockerfile"),
        ("monster-tamers-locust:scan", "backend/tests/load", "backend/tests/load/Dockerfile.locust"),
        ("monster-tamers-prepare-load:scan", "backend/tests/load", "backend/tests/load/Dockerfile"),
        ("monster-tamers-prepare-integration:scan", "backend/tests/integration", "backend/tests/integration/Dockerfile"),
        ("monster-tamers-stub:scan", "backend/tests/dependency-stub", "backend/tests/dependency-stub/Dockerfile"),
        ("monster-tamers-secrets:scan", ".", "scripts/Dockerfile.secrets"),
    ]
    extras = []
    if category in (None, "frontend"):
        extras.extend(frontend)
    if category in (None, "test-tools"):
        extras.extend(test_tools)
    for image, context, dockerfile in extras:
        run(["docker", "build", "-t", image, "-f", dockerfile, context])
        images_to_scan.append(image)
    # Keep a compact inventory of scanned image IDs and vulnerability counts.
    results = []
    for index, image in enumerate(images_to_scan):
        # Run separately so the CVE severity filter never suppresses secret findings.
        # Discard the scanner report inside the container to avoid publishing matched values.
        print(f"Checking {image} for embedded secrets", flush=True)
        # Apply the exact-fixture allow rule while keeping all other image secrets enabled.
        trivy(["image", "--quiet", "--scanners", "secret", "--secret-config",
               "/source/trivy-secret.yaml", "--exit-code", "1", "--output", "/dev/null", image],
              None, mount_source=True)
        # Findings without an available fix still fail the image scan.
        output = trivy(["image", "--quiet", "--scanners", "vuln", "--severity", "HIGH,CRITICAL", "--exit-code", "1", "--format", "json", image], f"image-{index}.json")
        info = json.loads(output)
        results.append({"image":image, "id":info.get("Metadata", {}).get("ImageID"), "high_critical":0})
    (REPORTS / "images-summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    # Configure UTF-8 output for Windows terminals and CI logs.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", action="store_true", help="Run all source and dependency checks")
    image_modes = parser.add_mutually_exclusive_group()
    image_modes.add_argument("--images", action="store_true", help="Build and scan Docker images")
    for category in ("backend", "frontend", "database", "test-tools"):
        image_modes.add_argument(f"--images-{category}", dest="image_category", action="store_const",
                                 const=category, help=f"Build and scan only {category} images")
    parser.add_argument("--python-static", action="store_true", help="Scan Python source with Bandit")
    parser.add_argument("--python-dependencies", action="store_true", help="Audit Python requirements with pip-audit")
    parser.add_argument("--javascript", action="store_true", help="Run ESLint and npm audit for frontend and Bruno")
    parser.add_argument("--trivy-source", action="store_true", help="Check tracked secrets and scan files and configuration")
    args = parser.parse_args()
    REPORTS.mkdir(exist_ok=True)
    # With no arguments, run all checks. Check tracked secrets before any local builds.
    run_all = not any(vars(args).values())
    all_code = run_all or args.code
    try:
        if all_code or args.trivy_source:
            check_secret_directory()
        if all_code or args.python_static:
            python_static()
        if all_code or args.python_dependencies:
            python_dependencies()
        if all_code or args.javascript:
            javascript()
        if all_code or args.trivy_source:
            trivy_source()
        if run_all or args.images or args.image_category:
            images(args.image_category)
    except (RuntimeError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    print("Security checks passed")
