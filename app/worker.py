"""Background worker (Celery with Valkey as the broker).

Phase 3 provides the worker process, its safe configuration and a `ping` task used by
health checks and tests. Phase 6 adds `pramaan.ocr`, Phase 8 `pramaan.verify`. Report jobs follow.

Only JSON is accepted for task messages and results, never pickle, so a forged message on
the queue cannot run code (threat T24, ASVS V1.5.2, D60).
"""

from __future__ import annotations

from functools import lru_cache

from celery import Celery

from . import models as _all_models  # noqa: F401 - every table, so foreign keys between modules resolve
from .config import Settings, get_settings
from .logs import configure_logging


def make_celery(settings: Settings) -> Celery:
    url = settings.valkey_url.get_secret_value()
    app = Celery("pramaan", broker=url, backend=url)
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        result_accept_content=["json"],
        enable_utc=True,
        timezone="UTC",
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_time_limit=600,
        task_soft_time_limit=540,
        worker_prefetch_multiplier=1,
        worker_hijack_root_logger=False,
        broker_connection_retry_on_startup=True,
        result_expires=3600,
    )

    @app.task(name="pramaan.ping")
    def ping() -> str:
        return "pong"

    @app.task(name="pramaan.ocr", bind=True, max_retries=3)
    def ocr(self, job_id: str) -> str:  # type: ignore[no-untyped-def]
        """OCR one stored version (Phase 6). Storage or database outages are retried with backoff."""
        import uuid

        from .legalhash.models import FAILED
        from .legalhash.ocr_task import TRANSIENT, _set, run_job
        sf, originals, derived = _resources(settings)
        try:
            return run_job(uuid.UUID(job_id), sf, originals, derived, field_key=settings.field_key(),
                           runtime=_runtime(settings), record_secret=(settings.record_signing_key.get_secret_value()
                                                                      if settings.record_signing_key else None))
        except TRANSIENT as e:
            if self.request.retries >= self.max_retries:
                from .db import utcnow
                _set(sf, uuid.UUID(job_id), status=FAILED, finished_at=utcnow(),
                     error="storage or database unavailable after retries")
                return FAILED
            raise self.retry(exc=e, countdown=5 * 2 ** self.request.retries) from e

    @app.task(name="pramaan.verify", bind=True, max_retries=3)
    def verify(self, job_id: str) -> str:  # type: ignore[no-untyped-def]
        """Check one candidate copy against its stored version (Phase 8)."""
        import uuid

        from .db import utcnow
        from .legalhash.models import FAILED
        from .legalhash.ocr_task import TRANSIENT, _set
        from .verify.task import run_verify
        sf, originals, _ = _resources(settings)
        key = settings.field_key()
        if key is None:
            _set(sf, uuid.UUID(job_id), status=FAILED, finished_at=utcnow(), error="the worker has no field key")
            return FAILED
        from .legalhash.registry import RegistryError
        try:
            runtime = _runtime(settings)
        except RegistryError as e:
            # A changed registry or config, or a swapped model file: nothing is checked with it.
            _set(sf, uuid.UUID(job_id), status=FAILED, finished_at=utcnow(), error=f"model check failed: {e}"[:500])
            return FAILED
        try:
            return run_verify(uuid.UUID(job_id), sf, originals, key, settings.build_commit, runtime=runtime)
        except TRANSIENT as e:
            if self.request.retries >= self.max_retries:
                _set(sf, uuid.UUID(job_id), status=FAILED, finished_at=utcnow(),
                     error="storage or database unavailable after retries")
                return FAILED
            raise self.retry(exc=e, countdown=5 * 2 ** self.request.retries) from e

    @app.task(name="pramaan.public_check", bind=True, max_retries=3)
    def public_check(self, check_id: str) -> str:  # type: ignore[no-untyped-def]
        """Check one upload from the public page (Phase 23): read its QR, check the QR and the copy, run the normal
        verify against that version, store one fixed outcome. The files are deleted when the check ends."""
        import uuid

        from .crypto.keys import SEAL_KEY_NAME
        from .legalhash.ocr_task import TRANSIENT
        from .verify.public_task import _finish, run_public_check
        from .verify.scratch import ValkeyScratch
        sf, originals, _ = _resources(settings)
        from .legalhash.registry import RegistryError
        scratch = ValkeyScratch(settings.valkey_url.get_secret_value())
        try:
            runtime = _runtime(settings)
        except RegistryError:
            _finish(sf, uuid.UUID(check_id), "unavailable", None, None)
            return "unavailable"
        ks = _ledger_keys(settings)
        try:
            return run_public_check(uuid.UUID(check_id), sf, originals, scratch,
                                    lambda: ks.public_keys(SEAL_KEY_NAME), settings.field_key(),
                                    settings.build_commit, runtime=runtime)
        except TRANSIENT as e:
            if self.request.retries >= self.max_retries:
                _finish(sf, uuid.UUID(check_id), "unavailable", None, None)
                scratch.delete(f"public:{check_id}:manifest")
                return "unavailable"
            raise self.retry(exc=e, countdown=5 * 2 ** self.request.retries) from e

    @app.task(name="pramaan.integrity_recheck")
    def integrity_recheck() -> str:
        """Re-check a bounded batch of stored originals (their SHA-256 and seal) and record a checkpoint each (Phase 24)."""
        from .crypto.keys import KeyError_
        from .investigate.recheck import recheck_batch
        sf, originals, _ = _resources(settings)
        try:
            ks = _ledger_keys(settings)
        except Exception:  # noqa: BLE001 - no key service: the check can not run
            return "no key service"
        try:
            r = recheck_batch(sf, originals, ks, settings)
        except KeyError_:
            return "key service not reachable"
        return f"{r.checked} checked: {r.equivalent} equivalent, {r.tampered} tampered, {r.inconclusive} inconclusive"

    @app.task(name="pramaan.seal_timestamp", bind=True, max_retries=60)
    def seal_timestamp(self, seal_id: str) -> str:  # type: ignore[no-untyped-def]
        """Time-stamp one seal (Phase 19). While the TSA is down the seal stays "timestamp pending" and the
        task retries with backoff (5 s, doubling, at most 5 minutes), for about 5 hours."""
        import uuid

        from .seal.service import TsaUnavailable, stamp_seal
        sf, _, _ = _resources(settings)
        try:
            return stamp_seal(uuid.UUID(seal_id), sf, settings)
        except TsaUnavailable as e:
            if self.request.retries >= self.max_retries:
                return "pending"  # still pending; `python -m app.seal.requeue` queues it again
            raise self.retry(exc=e, countdown=min(5 * 2 ** self.request.retries, 300)) from e

    @app.task(name="pramaan.ledger_sequence")
    def ledger_sequence() -> str:
        """Turn new custody events into signed log leaves and a signed tree head (Phase 20)."""
        from .ledger.sequencer import checkpoint_store, sequence_new
        ks = _ledger_keys(settings)
        r = sequence_new(_ledger_sessions(settings), ks, checkpoints=checkpoint_store(ks, settings.ledger_export_dir))
        return f"{r.status}: {r.added} added, tree size {r.tree_size}"

    @app.task(name="pramaan.ledger_check")
    def ledger_check() -> str:
        """Sequence late events, then check the whole log against the rows and the public keys (Phase 20)."""
        from .ledger.checker import run_check
        from .ledger.sequencer import checkpoint_store, sequence_late
        sf, ks = _ledger_sessions(settings), _ledger_keys(settings)
        cps = checkpoint_store(ks, settings.ledger_export_dir)
        late = sequence_late(sf, ks, checkpoints=cps)
        r = run_check(sf, ks, checkpoints=cps, stall_minutes=settings.ledger_stall_minutes)
        return (f"{'ok' if r.ok else 'PROBLEMS'}: {r.leaves_checked} leaves, {r.heads_checked} heads, "
                f"{r.new_alerts} new alerts, {late.late} late entries sequenced")

    @app.task(name="pramaan.ledger_export")
    def ledger_export() -> str:
        """Write today's signed tree head file if it is not there yet (Phase 20). Runs hourly, so a day
        with no tree head at midnight, or a worker that was down, still gets its file."""
        from .ledger.export import export_latest_head
        if not settings.ledger_export_dir:
            return "no export folder set"
        p = export_latest_head(_ledger_sessions(settings), _ledger_keys(settings), settings.ledger_export_dir)
        return f"exported {p.name}" if p else "no tree head yet"

    if settings.ledger_enabled:
        import tempfile

        from celery.schedules import crontab
        from celery.signals import worker_ready

        # Celery beat runs inside the worker (`-B`): one container, no second scheduler to keep running (D158).
        app.conf.beat_schedule = {
            "ledger-sequence": {"task": "pramaan.ledger_sequence", "schedule": float(settings.ledger_sequence_seconds),
                                "options": {"expires": 30}},
            "ledger-check": {"task": "pramaan.ledger_check", "schedule": 60.0 * settings.ledger_check_minutes,
                             "options": {"expires": 240}},
            "ledger-export": {"task": "pramaan.ledger_export", "schedule": crontab(minute="7")},
        }
        app.conf.beat_schedule_filename = f"{tempfile.gettempdir()}/celerybeat-schedule"

        @worker_ready.connect(weak=False)
        def _export_at_start(**_: object) -> None:
            app.send_task("pramaan.ledger_export", countdown=30)  # today's file after start if it is missing (the sequencer has run by then)

    if settings.integrity_recheck_enabled:
        import tempfile

        from celery.schedules import crontab

        schedule = dict(app.conf.beat_schedule or {})
        schedule["integrity-recheck"] = {"task": "pramaan.integrity_recheck", "schedule": crontab(minute="17"),
                                         "options": {"expires": 3000}}
        app.conf.beat_schedule = schedule
        app.conf.beat_schedule_filename = f"{tempfile.gettempdir()}/celerybeat-schedule"

    return app


@lru_cache(maxsize=1)
def _ledger_sessions(settings: Settings):  # type: ignore[no-untyped-def]
    from .db import get_engine, make_session_factory
    return make_session_factory(get_engine(settings))


@lru_cache(maxsize=1)
def _ledger_keys(settings: Settings):  # type: ignore[no-untyped-def]
    from .main import build_key_service
    return build_key_service(settings)


def _runtime(settings: Settings):  # type: ignore[no-untyped-def]
    """The Legal Hash runtime (signed registry and models), loaded once per worker process; None
    when no model folder is configured. Raises RegistryError for a bad registry or model file."""
    if not settings.legalhash_model_dir:
        return None
    from .legalhash.runtime import load_runtime
    return load_runtime(settings.legalhash_model_dir)


@lru_cache(maxsize=1)
def _resources(settings: Settings):  # type: ignore[no-untyped-def]
    """Database sessions and object stores, built once per worker process."""
    from .db import get_engine, make_session_factory
    from .evidence.storage import S3ObjectStore
    from .legalhash.derived import S3DerivedStore
    sf = make_session_factory(get_engine(settings))
    originals, derived = S3ObjectStore.from_settings(settings), S3DerivedStore.from_settings(settings)
    if settings.encrypt_at_rest:  # Phase 18: decrypt originals, encrypt and decrypt cleaned page images
        from .crypto.store import EncryptingDerivedStore, EncryptingObjectStore
        from .main import build_key_service
        ks = build_key_service(settings)
        originals, derived = EncryptingObjectStore(originals, ks, sf), EncryptingDerivedStore(derived, ks, sf)
        from .crypto.dbfield import set_key_service
        set_key_service(ks, allow_plain_rows=settings.allow_plain_content_rows)  # content rows
    return sf, originals, derived


def __getattr__(name: str) -> Celery:
    # `celery -A app.worker.celery_app worker` builds the app on first access.
    if name == "celery_app":
        s = get_settings()
        configure_logging(s.log_level)
        globals()["celery_app"] = make_celery(s)
        return globals()["celery_app"]
    raise AttributeError(name)
