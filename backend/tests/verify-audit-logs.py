"""Check security-stack container logs using one disposable player and unique canaries."""
import json
from pathlib import Path
import secrets
import subprocess

import requests


def main():
    root = Path(__file__).resolve().parents[2]
    base = "https://localhost:5400"
    client = requests.Session()
    client.verify = str(root / "backend/secrets/ca-bundle.pem")
    username = "audit-" + secrets.token_hex(8)
    password, incorrect = (secrets.token_urlsafe(24) for _ in range(2))

    # Assert each outcome so a broken login cannot silently skip a leak check.
    def expect(method, path, status, **kwargs):
        response = client.request(method, base + path, timeout=20, **kwargs)
        if response.status_code != status:
            raise RuntimeError(f"{path}: expected {status}, received {response.status_code}")
        return response

    expect("POST", "/register", 201, json={"username": username, "password": password})
    form = {"grant_type": "password", "username": username, "password": incorrect}
    expect("POST", "/token", 401, data=form)
    form["password"] = password
    login = expect("POST", "/token", 200, data=form).json()
    token = login["access_token"]
    player = login["player_id"]
    client.headers["Authorization"] = "Bearer " + token
    for route in ["", "/collection", "/team"]:
        expect("GET", f"/api/v1/players/{player}{route}", 200)
    expect("GET", "/api/v1/players/other-player", 403)

    # Read stdout and stderr together. Report only the service name on failure.
    services = ["auth", "api-gateway", "players", "us06-collection", "us10-catalog", "us14-encounters"]
    databases = ["mysql-" + name for name in ("auth", "players", "us06", "us10", "us14")]
    for service in services + databases:
        logs = subprocess.check_output(
            ["docker", "logs", f"monster-tamers-access-tests-{service}-1"],
            stderr=subprocess.STDOUT)
        if any(value.encode() in logs for value in (password, incorrect, token)):
            raise RuntimeError(f"Credential found in {service} logs")
        if service in ("auth", "api-gateway"):
            events = [json.loads(line) for line in logs.splitlines() if line.startswith(b'{"ts":')]
            if not any(event.get("user") == player for event in events):
                raise RuntimeError(f"Missing audit evidence for the test player in {service}")
    print("PASS: registration, failed and successful login, allowed and denied reads; checked 11 container logs")


if __name__ == "__main__":
    main()
