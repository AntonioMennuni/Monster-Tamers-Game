"""One identical gameplay cycle per simulated player, staged at 5/10/30 users."""
import json
import hashlib
import hmac
import os
import time
import uuid
from pathlib import Path

from gevent.queue import Empty, Queue
from locust import HttpUser, LoadTestShape, between, task
from locust.exception import StopUser


FIXTURE_PATH = Path("/mnt/locust/fixtures/players.json")
TLS_CA_BUNDLE = os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem")
with FIXTURE_PATH.open(encoding="utf-8") as fixture_file:
    PLAYER_IDS = json.load(fixture_file)["players"]
if len(PLAYER_IDS) != 30 or len({p["player_id"] for p in PLAYER_IDS}) != 30:
    raise RuntimeError("Locust requires 30 distinct prepared player IDs")

_available_players = Queue()
for _player_id in PLAYER_IDS:
    _available_players.put(_player_id)


class MonsterTamerUser(HttpUser):
    """A test player that calls only public REST endpoints on the Gateway."""
    wait_time = between(1, 3)

    def on_start(self):
        self.client.verify = TLS_CA_BUNDLE
        try:
            self.account = _available_players.get_nowait()
            self._returned = False
        except Empty as exc:
            raise StopUser("No unused prepared player ID remains") from exc


        self._token_expires = 0
        self.pending_encounter_id = None
        self.pending_request_id = None
        self.last_response_valid = True
        self.login()

    def login(self):
        """Un nuovo password grant rinnova l'accesso; non simuliamo un refresh token."""
        key = Path("/run/secrets/load-password-key").read_bytes().strip()
        password = hmac.new(key, self.account["username"].encode(), hashlib.sha256).hexdigest()
        with self.client.post("/token", name="POST login", catch_response=True, timeout=35,
                              data={"grant_type":"password", "username":self.account["username"], "password":password}) as response:
            try:
                auth = response.json()
                valid = (response.status_code == 200 and auth["player_id"] == self.account["player_id"]
                         and isinstance(auth["access_token"], str) and auth["expires_in"] == 300)
            except (ValueError, KeyError, TypeError):
                valid = False
            if not valid:
                response.failure("Authentication failed or returned an unexpected identity")
                raise StopUser("Authentication failed")
            self.player_id = auth["player_id"]
            self.client.headers["Authorization"] = "Bearer " + auth["access_token"]
            # Usiamo lo stesso orologio civile di exp; anche una pausa dell'host
            # puo far scadere i token mentre il timer delle fasi resta sospeso.
            self._token_expires = time.time() + auth["expires_in"] - 15
            response.success()

    def on_stop(self):
        # Consente di ripetere la prova dalla stessa pagina senza duplicare gli account attivi.
        if hasattr(self, "account") and not self._returned:
            self._returned = True
            _available_players.put(self.account)

    @staticmethod
    def encounter_response_problem(response, payload, expected_encounter_id=None):
        """Describe why this response is not yet a completed gameplay cycle."""
        if not isinstance(payload, dict):
            return "Encounter response must be a JSON object"
        encounter_id = payload.get("encounter_id")
        if not isinstance(encounter_id, str) or not encounter_id:
            return "Encounter response is missing its ID"
        if expected_encounter_id is not None and encounter_id != expected_encounter_id:
            return "Resolve returned a different encounter ID"
        if payload.get("status") == "pending":
            if response.status_code != 202:
                return "A pending encounter must be returned with HTTP 202"
            return "Encounter is pending; Locust will retry the same encounter"
        if payload.get("status") != "completed":
            return "Encounter did not reach the completed state"
        if response.status_code not in (200, 201):
            return "A completed encounter must be returned with HTTP 200 or 201"
        if payload.get("outcome") not in ("win", "draw", "loss"):
            return "Completed encounter has an invalid outcome"
        expected_xp = {"win": 50, "draw": 25, "loss": 0}[payload["outcome"]]
        if type(payload.get("xp_earned")) is not int or payload["xp_earned"] != expected_xp:
            return "Completed encounter has XP inconsistent with its outcome"
        if type(payload.get("xp_after")) is not int or payload["xp_after"] < expected_xp:
            return "Completed encounter is missing the resulting player XP total"
        return None

    def request_json(self, method, path, name, expected, response_check=None, **kwargs):
        """Check HTTP, JSON and optional business completion before marking success."""
        # Controllo prima di ogni chiamata: le prove ripetute possono durare oltre 5 minuti.
        if time.time() >= self._token_expires:
            self.login()
        self.last_response_valid = False
        with self.client.request(method, path, name=name, catch_response=True, timeout=35,
                                 **kwargs) as response:
            if response.status_code not in expected:
                response.failure(f"Unexpected HTTP {response.status_code}: {response.text[:300]}")
                return None
            try:
                payload = response.json()
            except ValueError:
                response.failure("Response body is not valid JSON")
                return None
            if response_check is not None:
                problem = response_check(response, payload)
                if problem:
                    # Anche 202 e HTTP valido, ma il ciclo di gioco non e finito.
                    # Lo registriamo come incompleto e ritentiamo lo stesso incontro.
                    response.failure(problem)
                    return payload
            response.success()
            self.last_response_valid = True
            return payload

    @task
    def gameplay_cycle(self):
        """Read game data, start a fresh encounter, and read its outcome/history."""
        player_path = f"/api/v1/players/{self.player_id}"
        collection = self.request_json(
            "GET", player_path + "/collection", "GET player collection", {200})
        if collection is None:
            return

        if self.request_json("GET", "/api/v1/catalog/monsters", "GET full catalog", {200}) is None:
            return
        if self.request_json("GET", player_path + "/team", "GET player team", {200}) is None:
            return

        # Una risposta persa non autorizza a creare un altro incontro. Manteniamo
        # la chiave fino al completamento e riprendiamo l'eventuale snapshot pendente.
        if self.pending_encounter_id:
            expected_encounter_id = self.pending_encounter_id
            encounter = self.request_json(
                "POST", f"{player_path}/encounters/{self.pending_encounter_id}/resolve",
                "POST resolve encounter", {200, 202},
                response_check=lambda response, payload: self.encounter_response_problem(
                    response, payload, expected_encounter_id), json={})
        else:
            # Se manca la risposta iniziale, riusiamo il request_id già inviato:
            # non creiamo un nuovo incontro mentre l'esito del primo è incerto.
            if self.pending_request_id is None:
                self.pending_request_id = "locust-" + uuid.uuid4().hex
            encounter = self.request_json(
                "POST", player_path + "/encounters", "POST start encounter", {200, 201, 202},
                response_check=self.encounter_response_problem,
                json={"request_id": self.pending_request_id})
        if encounter is None:
            return
        # Conserviamo l'ID anche quando Locust ha segnalato il 202 come ciclo
        # incompleto. La prossima iterazione invierà /resolve sullo stesso ID.
        returned_encounter_id = encounter.get("encounter_id")
        if self.pending_encounter_id is None and isinstance(returned_encounter_id, str):
            self.pending_encounter_id = returned_encounter_id
        if not self.last_response_valid:
            return
        # Gli ID vengono azzerati soltanto dopo aver validato status, outcome e XP.
        self.pending_encounter_id = None
        self.pending_request_id = None

        if self.request_json("GET", player_path + "/encounters", "GET encounter history", {200}) is None:
            return
        self.request_json("GET", player_path, "GET player profile", {200})


class FiveTenThirtyShape(LoadTestShape):
    """Hold 5, then 10, then 30 distinct players for one minute per stage."""
    stages = [
        {"duration": 60, "users": 5, "spawn_rate": 1},
        {"duration": 120, "users": 10, "spawn_rate": 1},
        {"duration": 180, "users": 30, "spawn_rate": 2},
    ]

    def tick(self):
        run_time = self.get_run_time()
        for stage in self.stages:
            if run_time < stage["duration"]:
                return stage["users"], stage["spawn_rate"]
        return None
