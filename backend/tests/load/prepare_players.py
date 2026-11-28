"""Prepara trenta account reali attraverso il solo Gateway HTTPS."""
import json
import hashlib
import hmac
import os
import secrets
import ssl
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

GATEWAY = os.environ.get("GATEWAY_URL", "https://api-gateway:8000").rstrip("/")
# Una configurazione errata non deve inviare password su HTTP o su file locali.
_target = urlsplit(GATEWAY)
if _target.scheme != "https" or not _target.hostname or _target.username or _target.password or _target.query or _target.fragment:
    raise RuntimeError("GATEWAY_URL must be an HTTPS origin without credentials")
OUTPUT = Path(os.environ.get("FIXTURES_FILE", "/fixtures/players.json"))
CONTEXT = ssl.create_default_context(cafile=os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem"))


def call(method, path, body=None, token=None, form=False):
    """Un errore di preparazione interrompe il test, invece di produrre utenti incompleti."""
    data = (urlencode(body).encode() if form else json.dumps(body).encode()) if body is not None else None
    headers = {"Content-Type":"application/x-www-form-urlencoded" if form else "application/json"}
    if token:headers["Authorization"]="Bearer "+token
    # GATEWAY e verificato HTTPS sopra; path e definito dalla nostra fixture.
    with urlopen(Request(GATEWAY+path,data=data,method=method,headers=headers),context=CONTEXT,timeout=30) as response:  # nosec B310
        return json.load(response)


def main():
    if int(os.environ.get("LOAD_PLAYER_COUNT", "30")) != 30:
        raise RuntimeError("The load profile requires 30 players")
    run = secrets.token_hex(4)
    accounts = []
    for index in range(30):
        username = f"locust_{run}_{index:02d}"
        # La fixture non conserva password: le ricostruiamo con una chiave di test segreta.
        key = Path("/run/secrets/load-password-key").read_bytes().strip()
        password = hmac.new(key, username.encode(), hashlib.sha256).hexdigest()
        created = call("POST", "/register", {"username":username,"password":password})
        auth = call("POST", "/token", {"grant_type":"password","username":username,"password":password},form=True)
        player_id, token = created["player_id"], auth["access_token"]
        collection = call("GET", f"/api/v1/players/{player_id}/collection", token=token)
        call("PUT", f"/api/v1/players/{player_id}/team", {"monster_ids":[m["id"] for m in collection["items"][:3]]}, token=token)
        accounts.append({"player_id":player_id,"username":username})
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(json.dumps({"players":accounts}),encoding="utf-8")
    temporary.replace(OUTPUT)
    print("Prepared 30 isolated authenticated players",flush=True)


if __name__ == "__main__":main()
