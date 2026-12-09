# Verify that application code configures TLS for database connections.
# Exercise the same database TLS requirements for every service that owns a database.
import pytest


@pytest.mark.parametrize("service_name", ["us06", "us10", "players", "us14", "auth"])
def test_database_connections_verify_server_certificate_and_identity(services, monkeypatch, service_name):
    # Each service configures a CA, certificate-chain verification, and hostname identity for MySQL.
    # Replace the connector so the test inspects options without opening a real connection.
    database = services[service_name].db
    expected_ca = f"/run/secrets/{service_name}-mysql-ca.pem"
    monkeypatch.setenv("DB_TLS_CA_FILE", expected_ca)
    calls = []
    sentinel = object()

    def connect(**kwargs):
        calls.append(kwargs)
        return sentinel

    monkeypatch.setattr(database.mysql.connector, "connect", connect)
    assert database.connect() is sentinel
    assert len(calls) == 1
    assert calls[0]["ssl_ca"] == expected_ca
    assert calls[0]["ssl_verify_cert"] is True
    assert calls[0]["ssl_verify_identity"] is True
