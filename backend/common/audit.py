# Emit one JSON audit record per event without request bodies, passwords, tokens, or query strings.
import json
import logging
import sys
from datetime import datetime, timezone

LOGGER = logging.getLogger("audit")
LOGGER.setLevel(logging.INFO)
# Flask configures a different logger; attach a handler here, including when tests run outside Flask.
if not LOGGER.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    LOGGER.addHandler(handler)


def audit(event, outcome, user="-", **facts):
    # Field names are selected by application code; external values are length-limited.
    allowed = {k: str(v)[:128] for k, v in facts.items()
               if k in {"method", "route", "status", "service"}}
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "event": str(event)[:32], "user": str(user)[:80], "outcome": outcome}
    record.update(allowed)
    LOGGER.info(json.dumps(record, ensure_ascii=True, separators=(",", ":")))
