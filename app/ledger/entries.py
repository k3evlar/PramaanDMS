"""What is hashed and what is signed in the transparency log (Phase 20). Pure functions.

Leaf data (canonical JSON, UTF-8: sorted keys, no spaces, ASCII only):

    {"event": {<all columns of the custody event>}, "index": I, "late": false,
     "prev_tree_size": I, "v": 1}

`prev_tree_size` is the tree size before this leaf (SECURITY_FORENSICS.md Part E); one leaf is added
at a time, so it equals the index. Times are ISO 8601 in UTC with microseconds and a trailing Z.

Signed messages (ASCII, one `name=value` per line, a fixed first line):

    entry: "pramaan-ledger-entry-v1\\nleaf_index=I\\nleaf_hash=<hex>\\n"
    head:  "pramaan-ledger-sth-v1\\ntree_size=N\\nroot_hash=<hex>\\ntimestamp=<ISO>\\n"

The key version is not inside a signed message: the key service signs with its latest version and
the row records which one. A verifier uses the public key of the recorded version.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ..custody.models import CustodyEvent
from .merkle import leaf_hash

LEAF_VERSION = 1
ENTRY_PREFIX = "pramaan-ledger-entry-v1"
HEAD_PREFIX = "pramaan-ledger-sth-v1"


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def event_dict(e: CustodyEvent) -> dict[str, Any]:
    """Every column of the custody event, as plain JSON values."""
    return {"id": e.id, "event_type": e.event_type, "actor_id": e.actor_id, "actor_role": e.actor_role,
            "case_id": str(e.case_id) if e.case_id else None,
            "document_id": str(e.document_id) if e.document_id else None,
            "version_id": str(e.version_id) if e.version_id else None, "request_id": e.request_id,
            "client_ip": e.client_ip, "reason": e.reason, "details": e.details,
            "occurred_at": iso(e.occurred_at)}


def leaf_data(index: int, event: dict[str, Any], late: bool = False) -> bytes:
    return canonical({"v": LEAF_VERSION, "index": index, "prev_tree_size": index, "late": late, "event": event})


def hash_of(data: bytes) -> str:
    return leaf_hash(data).hex()


def entry_message(index: int, leaf_hash_hex: str) -> bytes:
    return f"{ENTRY_PREFIX}\nleaf_index={index}\nleaf_hash={leaf_hash_hex}\n".encode("ascii")


def head_message(tree_size: int, root_hex: str, timestamp: datetime) -> bytes:
    return f"{HEAD_PREFIX}\ntree_size={tree_size}\nroot_hash={root_hex}\ntimestamp={iso(timestamp)}\n".encode("ascii")
