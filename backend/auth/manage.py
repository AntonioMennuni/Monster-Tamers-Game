# Create administrative or fixture accounts through the CLI; read the password from stdin.
# CLI utility for creating Auth accounts; passwords are read from stdin to avoid shell arguments.
import argparse
import sys
import uuid

import db
from app import USERNAME, valid_credentials
from passwords import hash_password


def main():
    # Validate account input before initializing the database or writing a record.
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("--role", choices=["player", "viewer", "admin"], default="player")
    parser.add_argument("--player-id", default=None)
    args = parser.parse_args()
    password = sys.stdin.readline().rstrip("\r\n")
    if not valid_credentials(args.username, password):
        parser.error("Invalid username or password format")
    player_id = args.player_id or str(uuid.uuid4())
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", player_id):
        parser.error("Invalid player ID")
    db.initialize()
    # Preserve existing credentials if the username is already registered.
    if db.get_user(args.username) is not None:
        print("Account already exists; credentials preserved")
        return
    db.create_user(player_id, args.username, hash_password(password), [args.role], args.username)
    print("Account created")


if __name__ == "__main__":
    main()
