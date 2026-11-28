"""Prova che i servizi validino JWT gia emessi anche mentre Auth e fermo."""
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
    # Questa e l'identita tecnica creata dal coordinatore della suite di sicurezza.
    password = (ROOT / "backend/secrets/test-admin-password").read_text(encoding="utf-8").strip()
    response = session.post(base + "/token", data={"grant_type":"password", "username":"security-admin", "password":password}, timeout=20)
    response.raise_for_status()
    payload = response.json()
    session.headers["Authorization"] = "Bearer " + payload["access_token"]
    player = "/api/v1/players/" + payload["player_id"]
    paths = ["/api/v1/catalog/monsters", player, player + "/collection", player + "/team"]

    def check():
        for path in paths:
            result = session.get(base + path, timeout=20)
            if result.status_code != 200:
                raise RuntimeError("A protected request failed during the decentralization probe")

    # Il primo passaggio riscalda anche il token di servizio usato da Incontri.
    check()
    container = args.project + "-auth-1"
    try:
        subprocess.run(["docker", "stop", "--time", "2", container], check=True, capture_output=True)
        check()
        print("PASS: four protected API requests succeeded with Auth stopped")
    finally:
        # Anche un'asserzione fallita deve lasciare di nuovo disponibile Auth.
        subprocess.run(["docker", "start", container], check=True, capture_output=True)
    print("Auth restarted; existing tokens remain bounded by their expiry")


if __name__ == "__main__":
    main()
