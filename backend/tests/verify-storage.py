"""Verifica UID, TLS MySQL e ciphertext senza stampare password o record."""
import argparse
import json
import subprocess


def query(container, database, sql, password=True, tls=True):
    """Il testo SQL e un argomento separato: non viene inserito nel codice della shell."""
    options = "--ssl-mode=VERIFY_IDENTITY --ssl-ca=/run/secrets/server.crt" if tls else "--ssl-mode=DISABLED"
    options += "" if password else " --skip-password"
    command = ('MYSQL_PWD="$(cat /run/secrets/db-password)" ' if password else "")
    command += 'mysql --batch --skip-column-names ' + options + ' -h "$1" -u "$MYSQL_USER" "$MYSQL_DATABASE" -e "$2"'
    return subprocess.run(["docker", "exec", container, "sh", "-c", command, "mysql-probe", "mysql-" + database, sql], capture_output=True, text=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="monster-tamers-prototype")
    args = parser.parse_args()
    if not args.project or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in args.project):
        parser.error("Invalid Docker project name")
    checks = {
        "auth": ["SELECT COUNT(*),COALESCE(SUM(payload LIKE 'enc:v1:%'),0) FROM accounts"],
        "players": ["SELECT COUNT(*),COALESCE(SUM(display_name LIKE 'enc:v1:%'),0) FROM players"],
        "us14": ["SELECT COUNT(*),COALESCE(SUM(JSON_UNQUOTE(payload) LIKE 'enc:v1:%'),0) FROM encounters",
                 "SELECT COUNT(*),COALESCE(SUM(JSON_UNQUOTE(monster_ids) LIKE 'enc:v1:%'),0) FROM teams"],
        "us06": ["SELECT COUNT(*),COALESCE(SUM(JSON_UNQUOTE(response_json) LIKE 'enc:v1:%'),0) FROM effect_receipts"],
    }
    for name in ["auth", "players", "us06", "us10", "us14"]:
        container = args.project + "-mysql-" + name + "-1"
        uid = subprocess.run(["docker", "exec", container, "id", "-u"], capture_output=True, text=True, check=True).stdout.strip()
        if uid == "0": raise RuntimeError("Database is running as root")
        result = query(container, name, "SHOW STATUS LIKE 'Ssl_cipher'")
        if result.returncode or len(result.stdout.strip().split()) < 2:
            raise RuntimeError("Verified database TLS connection failed")
        notls = query(container, name, "SELECT 1", tls=False)
        if notls.returncode == 0: raise RuntimeError("Unencrypted TCP connection was accepted")
        no_password = query(container, name, "SELECT 1", password=False)
        if no_password.returncode == 0: raise RuntimeError("Connection without password was accepted")
        for index, sql in enumerate(checks.get(name, [])):
            result = query(container, name, sql)
            if result.returncode:raise RuntimeError("Cannot inspect encrypted fields")
            count, encrypted = map(int, result.stdout.strip().split())
            if count != encrypted:raise RuntimeError("Private records are still stored in plaintext")
            print(json.dumps({"database":name,"check":index,"rows":count,"encrypted":encrypted,"tls":"verified","uid":uid}))
    print("Storage protection checks passed; empty tables contain no records to inspect")


if __name__ == "__main__":main()
