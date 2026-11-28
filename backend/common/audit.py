"""Eventi di audit: una riga JSON, senza body, password, token o query string."""
import json
import logging
import sys
from datetime import datetime, timezone

LOGGER = logging.getLogger("audit")
LOGGER.setLevel(logging.INFO)
# Flask configura il proprio logger, non questo: serve un handler anche fuori da pytest.
if not LOGGER.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    LOGGER.addHandler(handler)


def audit(event, outcome, user="-", **facts):
    # I nomi dei campi sono scelti dal codice, i valori esterni sono limitati.
    allowed = {k: str(v)[:128] for k, v in facts.items()
               if k in {"method", "route", "status", "service"}}
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "event": str(event)[:32], "user": str(user)[:80], "outcome": outcome}
    record.update(allowed)
    LOGGER.info(json.dumps(record, ensure_ascii=True, separators=(",", ":")))
