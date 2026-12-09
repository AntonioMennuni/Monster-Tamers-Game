# Authenticated encryption for private data; the key stays outside the database.
import json
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from common.secrets import read_secret

PREFIX = "enc:v1:"


class CorruptData(ValueError):
    # The data cannot be read with the expected key and context.
    pass


@lru_cache(maxsize=8)
def _cipher(path):
    return Fernet(read_secret("DATA_KEY", path).encode("ascii"))


def seal(value, context):
    # The context prevents valid ciphertexts from being swapped between resources.
    record = json.dumps({"context": context, "value": value}, ensure_ascii=True,
                        allow_nan=False, separators=(",", ":")).encode("utf-8")
    path = os.environ.get("DATA_KEY_FILE", "/run/secrets/data-key")
    return PREFIX + _cipher(path).encrypt(record).decode("ascii")


def unseal(value, context):
    if not isinstance(value, str) or not value.startswith(PREFIX):
        raise CorruptData("Unencrypted or unsupported private record")
    path = os.environ.get("DATA_KEY_FILE", "/run/secrets/data-key")
    try:
        record = json.loads(_cipher(path).decrypt(value[len(PREFIX):].encode("ascii")))
        if record.get("context") != context:
            raise CorruptData("Private record belongs to another resource")
        return record["value"]
    except (InvalidToken, ValueError, KeyError, TypeError) as exc:
        raise CorruptData("Private record integrity check failed") from exc


def seal_json(value, context):
    # An encrypted JSON string remains compatible with MySQL JSON columns.
    return json.dumps(seal(value, context))


def unseal_json(value, context):
    return unseal(json.loads(value), context)
