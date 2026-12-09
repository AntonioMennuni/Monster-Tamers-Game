# Apply atomic, replayable encounter effects to US-06's own data.
import json

import mysql.connector
from flask import jsonify

import db
from common import crypto
import rules


def error(code, message, status=400):
    return {"error": code, "message": message}, status


def apply(player_id, body, kind, fields, action):
    if not isinstance(body, dict) or set(body) != set(fields + ["operation_id"]):
        payload, status = error("invalid_request", "Expected operation_id and " + ", ".join(fields))
        return jsonify(payload), status
    operation_id = body["operation_id"]
    if not rules.valid_operation_id(operation_id):
        payload, status = error("invalid_operation_id", "Invalid operation ID")
        return jsonify(payload), status
    fingerprint = rules.fingerprint(kind, body)
    connection = None
    try:
        # Connection-establishment failures must also become a controlled 503 response.
        # The connection may not exist yet, so rollback and close operations need guards.
        connection = db.connect()
        cursor = connection.cursor(dictionary=True)
        # All encounter effects on a collection are serialized before receipt lookup.
        cursor.execute("SELECT player_id FROM player_collections WHERE player_id=%s FOR UPDATE", (player_id,))
        if cursor.fetchone() is None:
            payload, status = error("collection_not_found", "Initialize the player's collection first", 404)
        else:
            cursor.execute("SELECT fingerprint,response_json,http_status FROM effect_receipts WHERE player_id=%s AND operation_id=%s", (player_id, operation_id))
            previous = cursor.fetchone()
            if previous:
                if previous["fingerprint"] != fingerprint:
                    payload, status = error("operation_conflict", "Operation ID was already used for different data", 409)
                else:
                    payload, status = crypto.unseal_json(previous["response_json"], "receipt:" + player_id + ":" + operation_id), previous["http_status"]
            else:
                payload, status = action(cursor)
                if status < 400:
                    cursor.execute("INSERT INTO effect_receipts VALUES (%s,%s,%s,%s,%s)",
                                   (player_id, operation_id, fingerprint, crypto.seal_json(payload, "receipt:" + player_id + ":" + operation_id), status))
        if status < 400:
            connection.commit()
        else:
            connection.rollback()
        return jsonify(payload), status
    except mysql.connector.Error:
        if connection is not None:
            connection.rollback()
        return jsonify(error="collection_unavailable", message="Collection database is temporarily unavailable"), 503
    finally:
        if connection is not None:
            connection.close()


def reward(player_id, body, catalog_request, insert_monster):
    def action(cursor):
        monster_id = body["monster_id"]
        if not rules.valid_monster_id(monster_id):
            return error("invalid_monster_id", "Invalid catalog monster ID")
        monster, failure = catalog_request(f"/monsters/{monster_id}")
        if failure:
            return failure[0].get_json(), failure[1]
        cursor.execute("SELECT monster_id FROM player_monsters WHERE player_id=%s AND monster_id=%s", (player_id, monster_id))
        if cursor.fetchone():
            return error("monster_already_owned", "Player already owns this monster", 409)
        insert_monster(cursor, player_id, monster)
        return {"player_id": player_id, "monster": monster}, 201
    return apply(player_id, body, "reward", ["monster_id"], action)


def upgrade(player_id, monster_id, body):
    def action(cursor):
        return _upgrade_action(cursor, player_id, monster_id, body["amount"])
    # Include the resource identity in the receipt so an ID cannot target another monster.
    return apply(player_id, body, "upgrade:" + monster_id, ["amount"], action)


def upgrade_batch(player_id, body):
    # Apply one encounter's upgrades atomically, retaining one receipt per monster.
    if not isinstance(body, dict) or set(body) != {"items"} or not isinstance(body["items"], list):
        return error("invalid_request", "Expected an items array")
    items = body["items"]
    if not 1 <= len(items) <= 3:
        return error("invalid_request", "Expected between 1 and 3 upgrades")

    monster_ids, operation_ids = set(), set()
    prepared = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"operation_id", "monster_id", "amount"}:
            return error("invalid_request", "Each upgrade requires operation_id, monster_id and amount")
        operation_id, monster_id, amount = item["operation_id"], item["monster_id"], item["amount"]
        if not rules.valid_operation_id(operation_id):
            return error("invalid_operation_id", "Invalid operation ID")
        if not rules.valid_monster_id(monster_id):
            return error("invalid_monster_id", "Invalid catalog monster ID")
        if not rules.valid_amount(amount):
            return error("invalid_amount", "amount must be an integer between 0 and 1000000")
        if monster_id in monster_ids or operation_id in operation_ids:
            return error("invalid_request", "Monster and operation IDs must be unique in a batch")
        monster_ids.add(monster_id)
        operation_ids.add(operation_id)
        receipt_body = {"operation_id": operation_id, "amount": amount}
        prepared.append({
            "monster_id": monster_id,
            "amount": amount,
            "operation_id": operation_id,
            "fingerprint": rules.fingerprint("upgrade:" + monster_id, receipt_body),
        })

    connection = None
    try:
        connection = db.connect()
        cursor = connection.cursor(dictionary=True)
        # One collection lock and one transaction cover every monster in the encounter batch.
        cursor.execute("SELECT player_id FROM player_collections WHERE player_id=%s FOR UPDATE", (player_id,))
        if cursor.fetchone() is None:
            payload, status = error("collection_not_found", "Initialize the player's collection first", 404)
        else:
            results = []
            payload, status = None, 200
            for item in prepared:
                cursor.execute(
                    "SELECT fingerprint,response_json,http_status FROM effect_receipts WHERE player_id=%s AND operation_id=%s",
                    (player_id, item["operation_id"]),
                )
                previous = cursor.fetchone()
                if previous:
                    if previous["fingerprint"] != item["fingerprint"]:
                        payload, status = error(
                            "operation_conflict", "Operation ID was already used for different data", 409
                        )
                        break
                    results.append(crypto.unseal_json(
                        previous["response_json"], "receipt:" + player_id + ":" + item["operation_id"]
                    ))
                    continue

                result, result_status = _upgrade_action(cursor, player_id, item["monster_id"], item["amount"])
                if result_status >= 400:
                    payload, status = result, result_status
                    break
                cursor.execute(
                    "INSERT INTO effect_receipts VALUES (%s,%s,%s,%s,%s)",
                    (player_id, item["operation_id"], item["fingerprint"],
                     crypto.seal_json(result, "receipt:" + player_id + ":" + item["operation_id"]), result_status),
                )
                results.append(result)
            if status < 400:
                payload = {"player_id": player_id, "items": results}

        if status < 400:
            connection.commit()
        else:
            connection.rollback()
        return jsonify(payload), status
    except mysql.connector.Error:
        if connection is not None:
            connection.rollback()
        return jsonify(error="collection_unavailable", message="Collection database is temporarily unavailable"), 503
    finally:
        if connection is not None:
            connection.close()


def _upgrade_action(cursor, player_id, monster_id, amount):
    # Compute and persist one stat increase inside the caller's transaction.
    if not rules.valid_amount(amount):
        return error("invalid_amount", "amount must be an integer between 0 and 1000000")
    if not rules.valid_monster_id(monster_id):
        return error("invalid_monster_id", "Invalid catalog monster ID")
    cursor.execute(
        "SELECT rarity,forza,salute,velocita,resistenza FROM player_monsters WHERE player_id=%s AND monster_id=%s FOR UPDATE",
        (player_id, monster_id),
    )
    monster = cursor.fetchone()
    if monster is None:
        return error("owned_monster_not_found", "Player does not own this monster", 404)
    updated, maxed = rules.upgraded_stats(monster, amount)
    cursor.execute(
        "UPDATE player_monsters SET forza=%s,salute=%s,velocita=%s,resistenza=%s WHERE player_id=%s AND monster_id=%s",
        (*updated.values(), player_id, monster_id),
    )
    return {"player_id": player_id, "monster_id": monster_id, "amount": amount, "stats": updated,
            "maxed": maxed}, 200
