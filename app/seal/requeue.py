"""Queue the time-stamp job again for every seal that has no stored token (Phase 19).

    python -m app.seal.requeue

For a TSA that was down for longer than the task keeps retrying, or a queue that lost messages.
Safe to run any time: a seal that already has a token is skipped by the task.
"""

from __future__ import annotations

from ..config import get_settings
from ..db import get_engine, make_session_factory
from ..main import _celery_enqueue
from .service import pending_seal_ids


def main() -> int:
    s = get_settings()
    enqueue = _celery_enqueue(s, "pramaan.seal_timestamp")
    ids = pending_seal_ids(make_session_factory(get_engine(s)))
    for i in ids:
        enqueue(i)
    print(f"queued {len(ids)} pending seals")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
