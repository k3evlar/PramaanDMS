"""Shared helpers for backend tests. Every secret here is a test-only random-looking value."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.custody.models import CustodyEvent
from app.db import make_session_factory
from app.evidence.scan import CleanScanner
from app.evidence.storage import InMemoryObjectStore
from app.main import create_app
from app.models import Base

STRONG = "t3st-only-value-0123456789abcdef"


def settings_kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "env": "test",
        "database_url": f"postgresql+psycopg://pramaan_app:{STRONG}@localhost:5432/pramaan",
        "valkey_url": f"redis://:{STRONG}@localhost:6379/0",
        "s3_endpoint": "http://localhost:8333",
        "s3_access_key": "PRMTESTACCESSKEY0001",
        "s3_secret_key": STRONG,
        "openbao_addr": "http://localhost:8200",
        "openbao_token": STRONG,
        "clamav_host": "localhost",
        "clamav_port": 3310,
        "clamav_required": False,  # Phase 22: tests have no clamd; the scanner tests inject their own
        "health_timeout_seconds": 0.5,
    }
    base.update(overrides)
    return base


@pytest.fixture
def make_settings():
    def _make(**overrides: Any) -> Settings:
        return Settings(**settings_kwargs(**overrides))
    return _make


@dataclass
class Api:
    """The real app wired to SQLite in memory and the in-memory write-once store."""

    client: TestClient
    store: InMemoryObjectStore
    sf: sessionmaker[Session]
    queued: list[uuid.UUID] = field(default_factory=list)  # job ids the API put on the OCR queue
    verify_queued: list[uuid.UUID] = field(default_factory=list)  # and on the verify queue (Phase 8)
    seal_queued: list[uuid.UUID] = field(default_factory=list)  # seals waiting for a time-stamp (Phase 19)
    public_queued: list[uuid.UUID] = field(default_factory=list)  # public checks waiting for the worker (Phase 23)
    scratch: Any = None  # the short-lived storage of public checks (Phase 23)
    key_service: Any = None

    def as_user(self, user: str, role: str) -> dict[str, str]:
        return {"X-Pramaan-User": user, "X-Pramaan-Role": role}

    def account(self, user: str, role: str) -> None:
        """An account for `user` (Phase 17: only real accounts can be added to a case). Idempotent."""
        from app.auth.models import User

        with self.sf() as s, s.begin():
            if s.scalar(select(User.id).where(User.username == user)) is None:
                s.add(User(username=user, display_name=user, role=role, password_hash="not-a-hash"))

    def events(self, event_type: str | None = None) -> list[CustodyEvent]:
        with self.sf() as s:
            q = select(CustodyEvent).order_by(CustodyEvent.id)
            if event_type:
                q = q.where(CustodyEvent.event_type == event_type)
            return list(s.scalars(q))


@pytest.fixture(scope="session", autouse=True)
def _no_real_virus_scanner():  # type: ignore[no-untyped-def]
    """Apps built from settings get a clean stand-in instead of a clamd client (Phase 22): without it every
    upload in a test waits about 4 seconds for a refused connection to localhost. Session scope, so
    module-scoped apps are covered too. The scanner tests build their own scanners."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.evidence.scan.ClamdScanner", lambda *a, **k: CleanScanner())
        yield


@pytest.fixture(autouse=True)
def _content_encryption_off_after_each_test():  # type: ignore[no-untyped-def]
    """An app built with encryption on sets a per-process key service for content columns
    (app/crypto/dbfield.py); reset it so one test cannot change another's stored rows."""
    yield
    from app.crypto.dbfield import set_key_service

    set_key_service(None)


def sqlite_sessions() -> sessionmaker[Session]:
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk(conn, _):  # type: ignore[no-untyped-def]
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return make_session_factory(engine)


@pytest.fixture
def make_api(make_settings):  # type: ignore[no-untyped-def]
    def _make(**overrides: Any) -> Api:
        overrides.setdefault("dev_identity", True)
        overrides.setdefault("max_upload_bytes", 256 * 1024)
        overrides.setdefault("max_pages", 3)
        overrides.setdefault("max_image_pixels", 1_000_000)
        key_service = overrides.pop("key_service", None)  # Phase 19: tests pass a LocalKeyService to seal
        scanner = overrides.pop("scanner", CleanScanner())  # Phase 22: tests inject a fake scanner
        quarantine_store = overrides.pop("quarantine_store", None) or InMemoryObjectStore("pramaan-quarantine")
        store, sf, queued, verify_queued, seal_queued = InMemoryObjectStore(), sqlite_sessions(), [], [], []
        public_queued: list[uuid.UUID] = []
        from app.verify.scratch import InMemoryScratch

        scratch = InMemoryScratch()
        app = create_app(make_settings(**overrides), checks={}, session_factory=sf, object_store=store,
                         enqueue_ocr=queued.append, enqueue_verify=verify_queued.append,
                         enqueue_seal=seal_queued.append, enqueue_public=public_queued.append, scratch=scratch,
                         key_service=key_service, scanner=scanner, quarantine_store=quarantine_store)
        return Api(TestClient(app, raise_server_exceptions=False), store, sf, queued, verify_queued, seal_queued,
                   public_queued, scratch, key_service)
    return _make
