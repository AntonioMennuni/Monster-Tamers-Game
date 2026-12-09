# Verify that services validate issued JWTs even while Auth is stopped.
import argparse
from pathlib import Path
import subprocess

import requests

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="monster-tamers-access-tests")
    parser.add_argument("--port", type=int, default=5400)
    args = parser.parse_args()
    if not args.project or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in args.project):
        parser.error("Invalid Docker project name")
    if not 1 <= args.port <= 65535:
        parser.error("Invalid Gateway port")
    base = "https://localhost:" + str(args.port)
    session = requests.Session()
    session.verify = str(ROOT / "backend/secrets/ca-bundle.pem")
    # This is the service identity created by the security suite coordinator.
    password = (ROOT / "backend/secrets/test-admin-password").read_text(encoding="utf-8").strip()
    response = session.post(base + "/token", data={"grant_type":"password", "username":"security-admin", "password":password}, timeout=20)
    response.raise_for_status()
    payload = response.json()
    # Keep one signed token and reuse it after Auth stops to verify local JWT validation.
    session.headers["Authorization"] = "Bearer " + payload["access_token"]
    player = "/api/v1/players/" + payload["player_id"]
    paths = ["/api/v1/catalog/monsters", player, player + "/collection", player + "/team"]

    def check():
        # Exercise protected routes across the independently running backend services.
        for path in paths:
            result = session.get(base + path, timeout=20)
            if result.status_code != 200:
                raise RuntimeError("A protected request failed during the decentralization probe")

    # The first pass also warms the service token used by Encounters.
    check()
    container = args.project + "-auth-1"
    try:
        subprocess.run(["docker", "stop", "--time", "2", container], check=True, capture_output=True)
        check()
        # Successful requests here prove these services do not call Auth for each request.
        print("PASS: four protected API requests succeeded with Auth stopped")
    finally:
        # Auth must be available again even if an assertion fails.
        subprocess.run(["docker", "start", container], check=True, capture_output=True)
    print("Auth restarted; existing tokens remain bounded by their expiry")


if __name__ == "__main__":
    main()
