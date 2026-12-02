"""Controlli automatici locali/CI: nessuna esclusione delle CVE HIGH o CRITICAL."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "security-reports"
TRIVY = "aquasec/trivy:0.76.2"
SERVICES = ["gateway", "auth", "players", "us06", "us10", "us14"]


def run(command, report=None):
    """Conserva il report e propaga l'errore: una scansione fallita non diventa verde."""
    print("Running: " + " ".join(str(part) for part in command[:5]), flush=True)
    result = subprocess.run([str(part) for part in command], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if report:
        (REPORTS / report).write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        # I comandi di questo script non contengono credenziali o bearer token.
        print(result.stderr[-4000:], file=sys.stderr)
        if not report: print(result.stdout[-4000:], file=sys.stderr)
        raise RuntimeError("Security check failed: " + " ".join(str(p) for p in command[:4]))
    return result.stdout


def trivy(arguments, report):
    command = ["docker", "run", "--rm", "-v", "/var/run/docker.sock:/var/run/docker.sock",
               "-v", "monster-tamers-trivy-cache:/root/.cache/"]
    if arguments[0] in {"fs", "config"}:
        command += ["-v", str(ROOT) + ":/source:ro"]
    return run([*command, TRIVY, *arguments], report)


def code():
    """Analizza codice Python, dipendenze dirette/transitive, JavaScript e segreti."""
    run([sys.executable, "-m", "bandit", "-r", "backend", "scripts",
         "--severity-level", "medium", "-f", "json", "-o", REPORTS / "bandit.json", "--quiet"])
    requirements = [ROOT / "backend" / s / "requirements.txt" for s in SERVICES]
    requirements += [ROOT / "backend/tests/requirements-unit.txt", ROOT / "backend/tests/requirements-security.txt", ROOT / "backend/tests/load/requirements.txt"]
    for index, requirement in enumerate(requirements):
        run([sys.executable, "-m", "pip_audit", "-r", requirement, "--format", "json", "--progress-spinner", "off", "-o", REPORTS / f"pip-audit-{index}.json"])
    run(["docker", "build", "-f", "frontend/Dockerfile.analysis", "-t", "monster-tamers-js-analysis", "frontend"])
    run(["docker", "run", "--rm", "monster-tamers-js-analysis"], "eslint.txt")
    # Analizziamo anche il coordinatore Node; il file e montato in sola lettura.
    runner_mount = "type=bind,source=" + str(ROOT / "backend/tests/bruno-runner/run-bruno.cjs") + ",target=/analysis/run-bruno.cjs,readonly"
    run(["docker", "run", "--rm", "--mount", runner_mount, "monster-tamers-js-analysis", "node", "node_modules/eslint/bin/eslint.js", "run-bruno.cjs"], "eslint-runner.txt")
    # npm audit runs during image build; npm is then removed from the final image.
    run(["docker", "run", "--rm", "monster-tamers-js-analysis", "cat", "/analysis/npm-audit.json"], "npm-audit.json")
    # Il runner ha un proprio lockfile: controlliamo anche le sue dipendenze npm.
    run(["docker", "build", "-f", "backend/tests/bruno-runner/Dockerfile", "-t", "monster-tamers-bruno:4.3.0", "."])
    run(["docker", "run", "--rm", "--entrypoint", "npm", "--workdir", "/opt/bruno", "monster-tamers-bruno:4.3.0", "audit", "--omit=dev", "--audit-level=high", "--json"], "npm-audit-bruno.json")
    skips = ["--skip-dirs", "/source/backend/secrets", "--skip-dirs", "/source/.venv", "--skip-dirs", "/source/.venv-tests",
             "--skip-dirs", "/source/.venv-security", "--skip-dirs", "/source/tmp", "--skip-dirs", "/source/security-reports",
             "--skip-dirs", "/source/.git", "--skip-files", "*.pdf"]
    trivy(["fs", "--quiet", "--scanners", "secret", "--secret-config", "/source/trivy-secret.yaml", "--exit-code", "1", "--format", "json", *skips, "/source"], "secrets.json")
    trivy(["config", "--quiet", "--severity", "HIGH,CRITICAL", "--exit-code", "1", "--format", "json", *skips, "/source"], "configuration.json")


def images():
    """Costruisce e controlla anche database, frontend e immagini usate dai test."""
    compose = ["docker", "compose", "-p", "monster-tamers-image-scan", "-f", "backend/docker-compose.yml"]
    run(compose + ["build"])
    images_to_scan = sorted(set(run(compose + ["config", "--images"]).splitlines()))
    extras = [
        ("monster-tamers-js-analysis", "frontend", "frontend/Dockerfile.analysis"),
        ("monster-tamers-frontend:scan", "frontend", "frontend/Dockerfile"),
        ("monster-tamers-bruno:4.3.0", ".", "backend/tests/bruno-runner/Dockerfile"),
        ("monster-tamers-locust:scan", "backend/tests/load", "backend/tests/load/Dockerfile.locust"),
        ("monster-tamers-prepare-load:scan", "backend/tests/load", "backend/tests/load/Dockerfile"),
        ("monster-tamers-prepare-integration:scan", "backend/tests/integration", "backend/tests/integration/Dockerfile"),
        ("monster-tamers-stub:scan", "backend/tests/dependency-stub", "backend/tests/dependency-stub/Dockerfile"),
        ("monster-tamers-secrets:scan", ".", "scripts/Dockerfile.secrets"),
    ]
    for image, context, dockerfile in extras:
        run(["docker", "build", "-t", image, "-f", dockerfile, context])
        images_to_scan.append(image)
    results = []
    for index, image in enumerate(images_to_scan):
        # Anche i rilievi senza fix disponibile fanno fallire il controllo.
        output = trivy(["image", "--quiet", "--scanners", "vuln", "--severity", "HIGH,CRITICAL", "--exit-code", "1", "--format", "json", image], f"image-{index}.json")
        info = json.loads(output)
        results.append({"image":image, "id":info.get("Metadata", {}).get("ImageID"), "high_critical":0})
    (REPORTS / "images-summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", action="store_true", help="Solo analisi del codice e dipendenze")
    parser.add_argument("--images", action="store_true", help="Solo build e scansioni delle immagini")
    args = parser.parse_args()
    REPORTS.mkdir(exist_ok=True)
    try:
        if args.code or not args.images:code()
        if args.images or not args.code:images()
    except (RuntimeError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    print("Security checks passed")
