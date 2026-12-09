# Verify UIDs, MySQL TLS, and ciphertext without printing passwords or records.
import argparse
import json
import subprocess


def query(container, database, sql, password=True, tls=True):
    # SQL text is a separate argument; it is not inserted into shell code.
    # Toggle TLS or password auth only for the negative checks in main().
    options = "--ssl-mode=VERIFY_IDENTITY --ssl-ca=/run/secrets/server.crt" if tls else "--ssl-mode=DISABLED"
    options += "" if password else " --skip-password"
    command = ('MYSQL_PWD="$(cat /run/secrets/db-password)" ' if password else "")
    command += 'mysql --batch --skip-column-names ' + options + ' -h "$1" -u "$MYSQL_USER" "$MYSQL_DATABASE" -e "$2"'
    return subprocess.run(["docker", "exec", container, "sh", "-c", command, "mysql-probe", "mysql-" + database, sql], capture_output=True, text=True)


def verify_container(project, service, networks, database=False):
    # Check the main process and network configuration of the running container.
    container = f"{project}-{service}-1"
    status = subprocess.check_output(["docker", "exec", container, "cat", "/proc/1/status"], text=True)
    # The Uid line contains the real, effective, saved, and filesystem UIDs.
    uid = next(line.split()[2] for line in status.splitlines() if line.startswith("Uid:"))
    if int(uid) == 0:
        raise RuntimeError(f"{service}: PID 1 runs as root")

    # Read only network data; do not export the environment or secrets.
    settings = json.loads(subprocess.check_output(
        ["docker", "inspect", "--format", "{{json .NetworkSettings}}", container], text=True))
    expected = {f"{project}_{network}" for network in networks}
    if set(settings["Networks"]) != expected:
        raise RuntimeError(f"{service}: unexpected network membership, expected {sorted(expected)}")
    if database and any((settings["Ports"] or {}).values()):
        raise RuntimeError(f"{service}: database port published on the host")
    print(f"{service}: effective UID {uid}, expected networks verified")
    return uid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="monster-tamers-project")
    args = parser.parse_args()
    if not args.project or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in args.project):
        parser.error("Invalid Docker project name")
    checks = {
        # Compare total rows with rows whose sensitive fields carry the ciphertext marker.
        "auth": ["SELECT COUNT(*),COALESCE(SUM(payload LIKE 'enc:v1:%'),0) FROM accounts"],
        "players": ["SELECT COUNT(*),COALESCE(SUM(display_name LIKE 'enc:v1:%'),0) FROM players"],
        "us14": ["SELECT COUNT(*),COALESCE(SUM(JSON_UNQUOTE(payload) LIKE 'enc:v1:%'),0) FROM encounters",
                 "SELECT COUNT(*),COALESCE(SUM(JSON_UNQUOTE(monster_ids) LIKE 'enc:v1:%'),0) FROM teams"],
        "us06": ["SELECT COUNT(*),COALESCE(SUM(JSON_UNQUOTE(response_json) LIKE 'enc:v1:%'),0) FROM effect_receipts"],
    }
    verify_container(args.project, "api-gateway", ["services"])
    owners = {"auth": "auth", "players": "players", "us06": "us06-collection",
              "us10": "us10-catalog", "us14": "us14-encounters"}
    for name, owner in owners.items():
        data_network = f"{name}-data"
        verify_container(args.project, owner, ["services", data_network])
        container = args.project + "-mysql-" + name + "-1"
        uid = verify_container(args.project, f"mysql-{name}", [data_network], database=True)
        result = query(container, name, "SHOW STATUS LIKE 'Ssl_cipher'")
        if result.returncode or len(result.stdout.strip().split()) < 2:
            raise RuntimeError("Verified database TLS connection failed")
        notls = query(container, name, "SELECT 1", tls=False)
        if notls.returncode == 0: raise RuntimeError("Unencrypted TCP connection was accepted")
        no_password = query(container, name, "SELECT 1", password=False)
        if no_password.returncode == 0: raise RuntimeError("Connection without password was accepted")
        # Verify every stored private record is encrypted, without printing its contents.
        for index, sql in enumerate(checks.get(name, [])):
            result = query(container, name, sql)
            if result.returncode:raise RuntimeError("Cannot inspect encrypted fields")
            count, encrypted = map(int, result.stdout.strip().split())
            if count != encrypted:raise RuntimeError("Private records are still stored in plaintext")
            print(json.dumps({"database":name,"check":index,"rows":count,"encrypted":encrypted,"tls":"verified","uid":uid}))
    print("Storage protection checks passed; empty tables contain no records to inspect")


if __name__ == "__main__":main()
