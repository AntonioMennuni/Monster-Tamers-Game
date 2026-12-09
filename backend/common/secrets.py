# Read secrets from mounted files; do not embed fallback passwords in application code.
import os
from pathlib import Path


def read_secret(name, default=None):
    path = os.environ.get(name + "_FILE", default)
    if not path:
        raise RuntimeError("Missing secret file configuration: " + name)
    value = Path(path).read_text(encoding="utf-8").strip()
    if not value:
        raise RuntimeError("Empty secret file: " + name)
    return value
