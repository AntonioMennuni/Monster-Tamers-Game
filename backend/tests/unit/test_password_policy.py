# Password policy and Auth integration without a real database or network.
import pytest


@pytest.mark.parametrize("password", [
    "luna prato neve",              # Esattamente 15 caratteri, senza numeri o simboli.
    "nebbia lanterna castagno",    # Una frase con spazi e solo minuscole e ammessa.
    "NEBBIA LANTERNA CASTAGNO",
    "R7!vn2Q#s9Le4@p",
    "caffè e stelle nel bosco",    # Sono ammessi anche caratteri Unicode stampabili.
    " luna prato neve ",           # Gli spazi non vengono tolti dalla password.
    "luna " + "x" * 123,           # Il limite massimo di 128 caratteri e incluso.
])
def test_policy_accepts_long_passwords_without_composition_rules(services, password):
    # Length and predictability matter; uppercase letters, digits, and symbols are optional.
    assert services["auth"].password_policy.password_policy_error(password, "alice") is None


@pytest.mark.parametrize("password", [
    None, True, 12345, [], {}, "", "luna prato nev",  # 14 caratteri: sotto il minimo.
    "luna " + "x" * 124,                            # 129 caratteri: sopra il massimo.
    "nebbia\tlanterna castagno", "nebbia\nlanterna castagno",
    "nebbia\x00lanterna castagno", " " * 15,
    "a" * 15, "passwordpassword", "abcde" * 4,
    "qwertyuiopasdfgh", "123456789012345", "MonsterTamers123!",
    "monster tamers 123!",                            # La blocklist ignora spazi e maiuscole.
])
def test_policy_rejects_short_common_repetitive_or_invalid_passwords(services, password):
    # Every rejected value must have a reason, without performing I/O.
    assert services["auth"].password_policy.password_policy_error(password, "alice")


def test_password_cannot_be_the_username(services):
    # Reusing a username is not safe even when the value has 15 characters.
    assert services["auth"].password_policy.password_policy_error("QUESTO_E_UN_NOME", "questo_e_un_nome")


@pytest.mark.parametrize("password", ["troppo-corta", "passwordpassword", "qwertyuiopasdfgh"])
def test_registration_rejects_policy_before_saving_an_account(services, monkeypatch, password):
    # Reject the password before INSERT so no partial account is created.
    auth = services["auth"].app
    auth._attempts.clear()
    writes = []
    monkeypatch.setattr(auth.db, "create_user", lambda *args: writes.append(args))
    response = auth.app.test_client().post("/register", json={"username":"alice", "password":password})
    assert response.status_code == 400
    assert response.json["error"] == "invalid_request"
    assert response.json["message"] and password not in response.json["message"]
    assert writes == []


def test_registration_accepts_a_passphrase_and_saves_only_its_hash(services, monkeypatch, caplog):
    # Pass a valid passphrase unchanged to scrypt, including leading and trailing spaces.
    auth = services["auth"].app
    auth._attempts.clear()
    writes = []
    monkeypatch.setattr(auth.db, "create_user", lambda *args: writes.append(args))
    password = " luna prato neve "
    response = auth.app.test_client().post("/register", json={"username":"alice", "password":password})
    assert response.status_code == 201 and len(writes) == 1
    stored = writes[0][2]
    assert stored.startswith("scrypt$") and password not in stored
    assert services["auth"].passwords.verify_password(password, stored)
    assert not services["auth"].passwords.verify_password(password.strip(), stored)
    assert password not in response.get_data(as_text=True) and password not in caplog.text


@pytest.mark.parametrize("password", ["troppo-corta", "passwordpassword"])
def test_login_and_cli_share_the_new_policy(services, monkeypatch, password):
    # Login also rejects the old format before looking up the account.
    auth = services["auth"].app
    auth._attempts.clear()
    reads = []
    monkeypatch.setattr(auth.db, "get_user", lambda name: reads.append(name))
    response = auth.app.test_client().post("/token", data={"grant_type":"password", "username":"alice", "password":password})
    assert response.status_code == 400 and reads == []
    # manage.py calls this same validation function for technical test accounts.
    assert not auth.valid_credentials("alice", password)
