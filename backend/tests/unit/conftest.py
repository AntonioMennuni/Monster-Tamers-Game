# Shared fixtures load service functions and prevent external I/O.
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import mysql.connector
import pytest
import requests

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))


def load(folder, name):
    # Use a unique module name because each service has its own db.py and rules.py.
    qualified = f"unit_backend_{folder}_{name}"
    spec = importlib.util.spec_from_file_location(qualified, BACKEND / folder / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def security_material(tmp_path_factory):
    # Use ephemeral keys; unit tests never read secrets from the host computer.
    import os, time, jwt
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    directory = tmp_path_factory.mktemp("unit-security")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = directory / "jwt-public.pem"
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    private = directory / "jwt-private.pem"
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    data = directory / "data-key"; data.write_bytes(Fernet.generate_key())
    secret = directory / "password"; secret.write_text("unit-ephemeral-secret")
    for name, path in {"JWT_PUBLIC_KEY_FILE":public,"JWT_PRIVATE_KEY_FILE":private,"DATA_KEY_FILE":data,"DB_PASSWORD_FILE":secret,"LOOKUP_KEY_FILE":secret}.items():
        os.environ[name] = str(path)
    now = int(time.time())
    token = jwt.encode({"iss":"monster-tamers-auth","aud":"monster-tamers-api","sub":"unit-admin",
        "roles":["admin"],"scope":"catalog:read game:play","iat":now,"exp":now+7200},key,algorithm="RS256")
    return {"key":key,"token":token,"directory":directory}


@pytest.fixture(scope="session")
def services(security_material):
    # Import each module once; __main__ blocks do not start services or databases.
    result = {}
    for folder, dependencies in {
        "players": ("db", "rules"), "us06": ("db", "rules", "effects"),
        "us10": ("db", "football_art", "catalog"), "us14": ("db", "rules"), "gateway": (), "auth": ("db", "passwords", "password_policy"),
    }.items():
        modules = {}
        # Local imports such as import db resolve to the service currently under test.
        # Restore all temporary module aliases when this fixture scope ends.
        with pytest.MonkeyPatch.context() as imports:
            for name in dependencies:
                modules[name] = load(folder, name)
                imports.setitem(sys.modules, name, modules[name])
            modules["app"] = load(folder, "app")
            from flask.testing import FlaskClient
            class FixtureClient(FlaskClient):
                def open(self, *args, **kwargs):
                    headers = dict(kwargs.pop("headers", {}) or {})
                    headers.setdefault("Authorization", "Bearer " + security_material["token"])
                    return super().open(*args, headers=headers, **kwargs)
            modules["app"].app.test_client_class = FixtureClient
        result[folder] = SimpleNamespace(**modules)
    return result


@pytest.fixture(autouse=True)
def forbid_external_io(monkeypatch):
    # Any real network or MySQL call is a test failure, not a hidden dependency.
    def forbidden(*args, **kwargs):
        raise AssertionError("Un unit test ha tentato una connessione reale HTTP/MySQL")

    from common import security
    monkeypatch.setattr(security, "service_headers", lambda: {})
    monkeypatch.setattr(requests.sessions.Session, "request", forbidden)
    monkeypatch.setattr(mysql.connector, "connect", forbidden)
