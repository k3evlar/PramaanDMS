"""Daily export of the signed tree head (Phase 20).

`export_latest_head` writes `sth_YYYY-MM-DD.json` (UTC date) to the export folder: the latest signed
tree head and the public key of the version that signed it. The file is written once a day (an
existing file for the day is kept, never overwritten) and atomically (temporary file, then rename).
The Auditor copies these files off the machine: a head kept outside the system is what catches a
log that was rewritten and re-signed by someone with full database and key access.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..crypto.keys import LEDGER_KEY_NAME, KeyService
from ..db import utcnow
from .entries import iso
from .models import TreeHead

log = logging.getLogger("pramaan.ledger")
EXPORT_FORMAT = "pramaan-sth-export-v1"


def head_out(h: TreeHead) -> dict[str, Any]:
    return {"tree_size": h.tree_size, "root_hash": h.root_hash, "timestamp": iso(h.head_time),
            "key_name": h.key_name, "key_version": h.key_version, "algorithm": "Ed25519",
            "signature": h.signature}


def keys_out(keys: dict[int, bytes], only: int | None = None) -> dict[str, Any]:
    return {"name": LEDGER_KEY_NAME, "algorithm": "Ed25519",
            "versions": [{"version": v, "public_key_base64": base64.b64encode(k).decode()}
                         for v, k in sorted(keys.items()) if only is None or v == only]}


def export_path(directory: Path, day: date) -> Path:
    return directory / f"sth_{day.isoformat()}.json"


def export_latest_head(sf: sessionmaker[Session], ks: KeyService, directory: str | Path, *,
                       now: datetime | None = None) -> Path | None:
    """Write today's file. Returns its path, or None when there is no tree head yet.
    An existing file for the day is kept."""
    now = now or utcnow()
    target = export_path(Path(directory), now.date())
    if target.exists():
        return target
    with sf() as s:
        head = s.scalar(select(TreeHead).order_by(TreeHead.tree_size.desc()).limit(1))
        if head is None:
            return None
        doc = {"format": EXPORT_FORMAT, "exported_at": iso(now), "tree_head": head_out(head),
               "public_keys": keys_out(ks.public_keys(LEDGER_KEY_NAME), only=head.key_version)}
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    log.info("ledger: tree head exported", extra={"event": "ledger.exported", "tree_size": doc["tree_head"]["tree_size"],
                                                  "file": target.name})
    return target
