"""Phase 18: KEK rotation through the two-person rule, and the migration of files stored before
encryption. Exit criterion: rotation with no data loss."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.models import User
from app.config import Settings
from app.crypto import envelope
from app.crypto.keys import LocalKeyService
from app.crypto.migrate import migrate_derived, migrate_originals
from app.crypto.models import KeyUsage, ObjectKey
from app.crypto.store import EncryptingDerivedStore, EncryptingObjectStore
from app.custody.models import CustodyEvent
from app.evidence.storage import InMemoryObjectStore
from app.legalhash.derived import InMemoryDerivedStore
from app.main import create_app

from . import samples
from .conftest import settings_kwargs, sqlite_sessions

IO = {"X-Pramaan-User": "io.a", "X-Pramaan-Role": "IO"}
ADMIN = {"X-Pramaan-User": "adm.a", "X-Pramaan-Role": "ADMIN"}
SHO = {"X-Pramaan-User": "sho.a", "X-Pramaan-Role": "SUPERVISOR"}


def make(sf, inner, ks, encrypt: bool = True) -> TestClient:  # type: ignore[no-untyped-def]
    app = create_app(Settings(**settings_kwargs(dev_identity=True, encrypt_at_rest=encrypt, max_upload_bytes=256 * 1024,
                                                auth_secret_key="test-only-auth-key-" + "x" * 32)),
                     checks={}, session_factory=sf, object_store=inner, key_service=ks if encrypt else None,
                     enqueue_ocr=lambda _: None, enqueue_verify=lambda _: None)
    return TestClient(app, raise_server_exceptions=False)


def upload(c: TestClient, case: str, pages: int = 1) -> str:
    r = c.post(f"/cases/{case}/documents", headers=IO, data={"doc_type": "FIR", "title": "FIR 1/2026"},
               files={"file": ("fir.pdf", samples.pdf(pages), "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()["document_id"]


def page_ok(c: TestClient, doc: str) -> bool:
    r = c.get(f"/documents/{doc}/versions/1/pages/1", headers=IO)
    return r.status_code == 200 and r.content.startswith(b"\x89PNG")


@pytest.fixture
def world() -> dict[str, Any]:
    sf, inner, ks = sqlite_sessions(), InMemoryObjectStore(), LocalKeyService()
    with sf() as s, s.begin():
        for name, role in (("adm.a", "ADMIN"), ("sho.a", "SUPERVISOR")):
            s.add(User(username=name, display_name=name, role=role, password_hash="not-a-hash"))
    return {"sf": sf, "inner": inner, "ks": ks}


def test_rotation_needs_two_people_rewraps_everything_and_loses_nothing(world: dict[str, Any]) -> None:
    sf, inner, ks = world["sf"], world["inner"], world["ks"]
    c = make(sf, inner, ks)
    case = c.post("/cases", json={"title": "Rotation case"}, headers=IO).json()["id"]
    docs = [upload(c, case), upload(c, case, 2)]
    ask = {"action": "key.rotate", "target": "pramaan-kek", "reason": "Yearly rotation of the key-encryption key"}
    assert c.post("/approvals", json={**ask, "target": "other-key"}, headers=ADMIN).status_code == 422
    rid = c.post("/approvals", json=ask, headers=ADMIN).json()["id"]
    assert c.post(f"/approvals/{rid}/approve", json={}, headers=ADMIN).status_code == 403  # not alone
    assert c.post(f"/approvals/{rid}/execute", json={}, headers=ADMIN).status_code == 409  # not before approval
    assert c.post(f"/approvals/{rid}/approve", json={}, headers=SHO).status_code == 200
    r = c.post(f"/approvals/{rid}/execute", json={}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["result"] | {"note": ""} == {"key": "pramaan-kek", "previous_version": 1, "new_version": 2,
                                                 "data_keys_rewrapped": 2, "note": ""}
    # No data loss: retire version 1 entirely; every file still opens through its re-wrapped key.
    ks.min_decryption_version = 2
    assert all(page_ok(c, d) for d in docs)
    with sf() as s:
        assert sorted((r.reason, r.kek_version) for r in s.scalars(select(ObjectKey))) == \
            [("rotated", 2), ("rotated", 2), ("stored", 1), ("stored", 1)]
        ops = [u.operation for u in s.scalars(select(KeyUsage).order_by(KeyUsage.id))]
        assert ops.count("rotate") == 1 and ops.count("rewrap") == 2
        ev = s.scalars(select(CustodyEvent).where(CustodyEvent.event_type == "key.rotated")).one()
        assert ev.details["approved_by"] == "sho.a" and ev.details["data_keys_rewrapped"] == 2
    new_doc = upload(c, case)  # new files use version 2
    with sf() as s:
        assert {r.kek_version for r in s.scalars(select(ObjectKey).where(ObjectKey.reason == "stored"))} == {1, 2}
    assert page_ok(c, new_doc)


def test_rotation_can_run_again_and_old_rows_stay(world: dict[str, Any]) -> None:
    from app.crypto.rotate import rotate_kek

    sf, inner, ks = world["sf"], world["inner"], world["ks"]
    c = make(sf, inner, ks)
    case = c.post("/cases", json={"title": "Two rotations"}, headers=IO).json()["id"]
    doc = upload(c, case)
    for expected in (2, 3):
        with sf() as s, s.begin():
            assert rotate_kek(s, ks, actor="test")["new_version"] == expected
    ks.min_decryption_version = 3
    assert page_ok(c, doc)
    with sf() as s:
        assert [r.kek_version for r in s.scalars(select(ObjectKey).order_by(ObjectKey.kek_version))] == [1, 2, 3]


def test_migration_encrypts_files_stored_before_encryption(world: dict[str, Any]) -> None:
    sf, inner, ks = world["sf"], world["inner"], world["ks"]
    old = make(sf, inner, ks, encrypt=False)  # before Phase 18
    case = old.post("/cases", json={"title": "Old case"}, headers=IO).json()["id"]
    doc = upload(old, case)
    [key] = inner.keys()
    assert not envelope.is_encrypted(inner._objects[key][0].data)
    enc = EncryptingObjectStore(inner, ks, sf)
    rep = migrate_originals(sf, inner, enc, dry_run=True)
    assert (rep.migrated, inner.keys()) == (1, [key])  # a dry run writes nothing
    rep = migrate_originals(sf, inner, enc)
    assert (rep.migrated, rep.already, rep.mismatched, rep.plaintext_left_in_storage) == (1, 0, [], 1)
    assert inner.keys() == [key, f"{key}.enc"] and envelope.is_encrypted(inner._objects[f"{key}.enc"][0].data)
    new = make(sf, inner, ks)  # after Phase 18
    assert page_ok(new, doc)
    with sf() as s:
        ops = [u.operation for u in s.scalars(select(KeyUsage))]
        assert "plaintext" not in ops and "unwrap" in ops  # the read went to the encrypted copy
    again = migrate_originals(sf, inner, enc)
    assert (again.migrated, again.already, again.plaintext_left_in_storage) == (0, 1, 1)


def test_migration_refuses_a_file_changed_in_storage(world: dict[str, Any]) -> None:
    sf, inner, ks = world["sf"], world["inner"], world["ks"]
    old = make(sf, inner, ks, encrypt=False)
    case = old.post("/cases", json={"title": "Old case"}, headers=IO).json()["id"]
    upload(old, case)
    [key] = inner.keys()
    inner._objects[key][0].data += b"tampered"
    rep = migrate_originals(sf, inner, EncryptingObjectStore(inner, ks, sf))
    assert rep.migrated == 0 and len(rep.mismatched) == 1 and inner.keys() == [key]


def test_migration_encrypts_cleaned_page_images_in_place(world: dict[str, Any]) -> None:
    sf, ks = world["sf"], world["ks"]
    plain = InMemoryDerivedStore()
    plain.put("pages/v1/1.png", b"\x89PNG old image" * 5, "image/png")
    enc = EncryptingDerivedStore(plain, ks, sf)
    assert migrate_derived(sf, plain, enc) == 1
    assert envelope.is_encrypted(plain.objects["pages/v1/1.png"]) and enc.read("pages/v1/1.png") == b"\x89PNG old image" * 5
    assert migrate_derived(sf, plain, enc) == 0
