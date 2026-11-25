"""Phase 18 encryption at rest: envelope encryption, key services, encrypting stores, key-use log."""

from __future__ import annotations

import hashlib
import io
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app.crypto import envelope
from app.crypto.keys import KeyError_, LocalKeyService, OpenBaoKeyService
from app.crypto.models import KeyUsage, ObjectKey
from app.crypto.store import EncryptingDerivedStore, EncryptingObjectStore
from app.evidence.storage import InMemoryObjectStore, b64
from app.legalhash.derived import InMemoryDerivedStore

from . import samples
from .conftest import settings_kwargs, sqlite_sessions

RETAIN = datetime.now(timezone.utc) + timedelta(days=1)
SECRET_TEXT = b"FIR 142/2026 Station Road theft narrative " * 20


def put(store, key: str, data: bytes):  # type: ignore[no-untyped-def]
    return store.put_original(key, io.BytesIO(data), size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                              md5_b64=b64(hashlib.md5(data, usedforsecurity=False).digest()),
                              media_type="application/pdf", retain_until=RETAIN)


@pytest.fixture
def enc():  # type: ignore[no-untyped-def]
    sf = sqlite_sessions()
    inner, ks = InMemoryObjectStore(), LocalKeyService()
    return EncryptingObjectStore(inner, ks, sf), inner, ks, sf


# ---- key service --------------------------------------------------------------------------

def test_local_key_service_wraps_rotates_and_keeps_old_versions_for_decrypt() -> None:
    ks = LocalKeyService()
    dek = b"k" * 32
    w1, v1 = ks.wrap(dek)
    assert v1 == 1 and w1.startswith("local:v1:") and dek not in w1.encode()
    assert ks.rotate() == 2
    w2, v2 = ks.wrap(dek)
    assert v2 == 2 and ks.unwrap(w1) == dek and ks.unwrap(w2) == dek  # old version still opens
    r, rv = ks.rewrap(w1)
    assert rv == 2 and ks.unwrap(r) == dek
    ks.min_decryption_version = 2
    with pytest.raises(KeyError_):
        ks.unwrap(w1)


# ---- envelope -----------------------------------------------------------------------------

def test_envelope_round_trip_and_tamper_detection() -> None:
    dek, assoc = b"d" * 32, envelope.aad("pramaan-originals", "originals/a/1/x")
    blob = envelope.seal(SECRET_TEXT, dek, wrapped="local:v1:abc", kek="pramaan-kek", kek_version=1, assoc=assoc)
    assert blob.startswith(envelope.MAGIC) and SECRET_TEXT[:20] not in blob
    assert envelope.open_blob(blob, dek, assoc) == SECRET_TEXT
    flipped = bytearray(blob)
    flipped[-5] ^= 1
    with pytest.raises(envelope.IntegrityError_):
        envelope.open_blob(bytes(flipped), dek, assoc)  # one changed byte
    with pytest.raises(envelope.IntegrityError_):
        envelope.open_blob(blob[:-10], dek, assoc)  # truncated
    with pytest.raises(envelope.IntegrityError_):
        envelope.open_blob(blob, dek, envelope.aad("pramaan-originals", "originals/b/1/y"))  # moved to another key
    with pytest.raises(envelope.IntegrityError_):
        envelope.open_blob(envelope.MAGIC + b"{not json\n" + b"x", dek, assoc)


# ---- encrypting originals store -----------------------------------------------------------

def test_stored_bytes_are_unreadable_and_reads_return_the_original(enc) -> None:  # type: ignore[no-untyped-def]
    store, inner, ks, sf = enc
    obj = put(store, "originals/d1/1/abc", SECRET_TEXT)
    raw = inner.read(obj.key, obj.version_id)
    assert raw.startswith(envelope.MAGIC) and b"Station Road" not in raw and len(raw) > len(SECRET_TEXT)
    assert obj.sha256 == hashlib.sha256(SECRET_TEXT).hexdigest() and obj.size == len(SECRET_TEXT)  # evidence hash
    assert store.read(obj.key, obj.version_id) == SECRET_TEXT
    with sf() as s:
        row = s.scalars(select(ObjectKey)).one()
        assert (row.kek_version, row.reason, row.alg) == (1, "stored", "AES-256-GCM")
        assert row.ciphertext_sha256 == hashlib.sha256(raw).hexdigest()
        assert [u.operation for u in s.scalars(select(KeyUsage).order_by(KeyUsage.id))] == ["wrap", "unwrap"]


def test_a_changed_stored_object_is_refused(enc) -> None:  # type: ignore[no-untyped-def]
    store, inner, ks, sf = enc
    obj = put(store, "originals/d1/1/abc", SECRET_TEXT)
    v = inner._objects[obj.key][0]
    v.data = v.data[:-1] + bytes([v.data[-1] ^ 1])  # someone with storage access flips one bit
    with pytest.raises(envelope.IntegrityError_):
        store.read(obj.key, obj.version_id)


def test_a_swapped_stored_object_is_refused(enc) -> None:  # type: ignore[no-untyped-def]
    store, inner, ks, sf = enc
    a = put(store, "originals/d1/1/aaa", SECRET_TEXT)
    b = put(store, "originals/d2/1/bbb", b"another document " * 30)
    inner._objects[b.key][0].data = inner.read(a.key, a.version_id)  # copy A's ciphertext over B
    with pytest.raises(Exception):
        store.read(b.key, b.version_id)


def test_the_key_service_down_means_no_store_and_no_read(enc) -> None:  # type: ignore[no-untyped-def]
    store, inner, ks, sf = enc
    obj = put(store, "originals/d1/1/abc", SECRET_TEXT)

    def down(*a, **k):  # type: ignore[no-untyped-def]
        raise KeyError_("key service unreachable")

    ks.wrap = down  # type: ignore[method-assign]
    ks.unwrap = down  # type: ignore[method-assign]
    with pytest.raises(KeyError_):
        put(store, "originals/d3/1/ccc", SECRET_TEXT)
    with pytest.raises(KeyError_):
        store.read(obj.key, obj.version_id)
    assert inner.keys() == ["originals/d1/1/abc"]  # nothing written in clear


def test_a_legacy_plaintext_object_is_read_and_logged(enc) -> None:  # type: ignore[no-untyped-def]
    store, inner, ks, sf = enc
    old = put(inner, "originals/old/1/zzz", SECRET_TEXT)  # stored before Phase 18
    assert store.read(old.key, old.version_id) == SECRET_TEXT
    with sf() as s:
        assert s.scalars(select(KeyUsage.operation)).all() == ["plaintext"]


def test_rotated_keys_still_open_old_objects(enc) -> None:  # type: ignore[no-untyped-def]
    store, inner, ks, sf = enc
    obj = put(store, "originals/d1/1/abc", SECRET_TEXT)
    ks.rotate()
    assert store.read(obj.key, obj.version_id) == SECRET_TEXT  # old KEK version kept for decrypt
    assert put(store, "originals/d2/1/def", b"new one " * 10).sha256  # new objects use version 2
    with sf() as s:
        assert sorted(r.kek_version for r in s.scalars(select(ObjectKey))) == [1, 2]


def test_derived_images_are_encrypted_too() -> None:
    sf = sqlite_sessions()
    inner, ks = InMemoryDerivedStore(), LocalKeyService()
    d = EncryptingDerivedStore(inner, ks, sf)
    d.put("pages/v1/1.png", b"\x89PNG page image bytes" * 10, "image/png")
    assert inner.objects["pages/v1/1.png"].startswith(envelope.MAGIC)
    assert d.read("pages/v1/1.png") == b"\x89PNG page image bytes" * 10
    d.put("pages/v1/1.png", b"\x89PNG rebuilt" * 10, "image/png")  # re-OCR writes the same key again
    assert d.read("pages/v1/1.png") == b"\x89PNG rebuilt" * 10


# ---- the API with encryption on ------------------------------------------------------------

def test_upload_and_page_preview_work_with_encryption_on() -> None:
    from app.config import Settings
    from app.main import create_app

    sf, inner, ks = sqlite_sessions(), InMemoryObjectStore(), LocalKeyService()
    app = create_app(Settings(**settings_kwargs(dev_identity=True, encrypt_at_rest=True, max_upload_bytes=256 * 1024)),
                     checks={}, session_factory=sf, object_store=inner, key_service=ks,
                     enqueue_ocr=lambda _: None, enqueue_verify=lambda _: None)
    c = TestClient(app, raise_server_exceptions=False)
    io_ = {"X-Pramaan-User": "io.a", "X-Pramaan-Role": "IO"}
    case = c.post("/cases", json={"title": "Encrypted case"}, headers=io_).json()["id"]
    pdf = samples.pdf()
    r = c.post(f"/cases/{case}/documents", headers=io_, data={"doc_type": "FIR", "title": "FIR 9/2026"},
               files={"file": ("fir.pdf", pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    assert r.json()["sha256"] == hashlib.sha256(pdf).hexdigest()  # the evidence hash is of what was received
    [key] = inner.keys()
    raw = inner._objects[key][0].data
    assert raw.startswith(envelope.MAGIC) and pdf not in raw
    page = c.get(f"/documents/{r.json()['document_id']}/versions/1/pages/1", headers=io_)
    assert page.status_code == 200 and page.content.startswith(b"\x89PNG")  # decrypted for an allowed reader


def test_encryption_on_without_a_key_service_refuses_to_start() -> None:
    from app.config import ConfigError, Settings
    from app.main import create_app

    with pytest.raises(ConfigError, match="OpenBao token"):
        create_app(Settings(**settings_kwargs(encrypt_at_rest=True, openbao_token=None)), checks={},
                   session_factory=sqlite_sessions(), object_store=InMemoryObjectStore())


# ---- named secrets from OpenBao --------------------------------------------------------------

def test_named_secrets_fill_settings_from_the_key_service() -> None:
    from app.config import Settings, with_openbao_secrets

    ks = LocalKeyService({"auth_secret": "a" * 40, "field_hmac": "f" * 40})
    s = Settings(**settings_kwargs(openbao_secrets="auth_secret,field_hmac"))
    filled = with_openbao_secrets(s, ks)
    assert filled.auth_secret_key.get_secret_value() == "a" * 40  # type: ignore[union-attr]
    assert filled.field_key() == b"f" * 40
    kept = with_openbao_secrets(Settings(**settings_kwargs(openbao_secrets="auth_secret",
                                                           auth_secret_key="test-only-auth-key-" + "x" * 32)), ks)
    assert kept.auth_secret_key.get_secret_value().startswith("test-only")  # type: ignore[union-attr]


def test_a_missing_secret_fails_closed() -> None:
    from app.config import ConfigError, Settings, with_openbao_secrets

    with pytest.raises(ConfigError, match="record_signing") as e:
        with_openbao_secrets(Settings(**settings_kwargs(openbao_secrets="record_signing")), LocalKeyService())
    assert "x" * 10 not in str(e.value)
    assert SecretStr  # imported for the settings type


# ---- the OpenBao client ------------------------------------------------------------------------

def test_openbao_client_speaks_transit_and_kv() -> None:
    seen: list[tuple[str, str, dict]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content or b"{}")
        seen.append((req.method, req.url.path, body))
        assert req.headers["X-Vault-Token"] == "t0ken"
        if req.url.path == "/v1/transit/encrypt/pramaan-kek":
            return httpx.Response(200, json={"data": {"ciphertext": "vault:v3:WRAPPED"}})
        if req.url.path == "/v1/transit/decrypt/pramaan-kek":
            return httpx.Response(200, json={"data": {"plaintext": "ZGVr"}})
        if req.url.path == "/v1/transit/keys/pramaan-kek":
            return httpx.Response(200, json={"data": {"latest_version": 3}})
        if req.url.path == "/v1/pramaan-kv/data/field_hmac":
            return httpx.Response(200, json={"data": {"data": {"value": "secret-value"}}})
        return httpx.Response(403, json={"errors": ["permission denied: path transit/keys/pramaan-kek/rotate"]})

    client = httpx.Client(base_url="http://bao:8200", transport=httpx.MockTransport(handler),
                          headers={"X-Vault-Token": "t0ken"})
    ks = OpenBaoKeyService("http://bao:8200", "t0ken", client=client)
    assert ks.wrap(b"dek") == ("vault:v3:WRAPPED", 3)
    assert seen[0][2] == {"plaintext": "ZGVr"}  # base64 of the data key
    assert ks.unwrap("vault:v3:WRAPPED") == b"dek"
    assert ks.latest_version() == 3 and ks.secret("field_hmac") == "secret-value"
    with pytest.raises(KeyError_) as e:
        ks.rotate()
    assert "permission denied" not in str(e.value) and "403" in str(e.value)  # status only, no echoed details


# ---- review fixes (Phase 18 review findings 1, 3, 4) ------------------------------------------

def test_a_tampered_encrypted_original_is_reported_as_changed_not_as_an_outage() -> None:
    from app.config import Settings
    from app.main import create_app

    sf, inner, ks = sqlite_sessions(), InMemoryObjectStore(), LocalKeyService()
    app = create_app(Settings(**settings_kwargs(dev_identity=True, encrypt_at_rest=True, max_upload_bytes=256 * 1024)),
                     checks={}, session_factory=sf, object_store=inner, key_service=ks,
                     enqueue_ocr=lambda _: None, enqueue_verify=lambda _: None)
    c = TestClient(app, raise_server_exceptions=False)
    io_ = {"X-Pramaan-User": "io.a", "X-Pramaan-Role": "IO"}
    case = c.post("/cases", json={"title": "Tamper case"}, headers=io_).json()["id"]
    doc = c.post(f"/cases/{case}/documents", headers=io_, data={"doc_type": "FIR", "title": "FIR 9/2026"},
                 files={"file": ("fir.pdf", samples.pdf(), "application/pdf")}).json()["document_id"]
    [key] = inner.keys()
    v = inner._objects[key][0]
    v.data = v.data[:-1] + bytes([v.data[-1] ^ 1])
    r = c.get(f"/documents/{doc}/versions/1/pages/1", headers=io_)
    assert r.status_code == 409 and r.json()["error"] == "original_changed" and "integrity" in r.json()["message"]


def test_the_ocr_job_names_a_tampered_encrypted_original() -> None:
    import uuid as uuid_

    import pytest as pytest_

    from app.crypto.envelope import IntegrityError_
    from app.evidence.storage import StorageError
    from app.legalhash.ocr_task import TRANSIENT, JobFailed, read_checked

    assert not issubclass(IntegrityError_, StorageError) and not issubclass(IntegrityError_, TRANSIENT)
    sf, inner, ks = sqlite_sessions(), InMemoryObjectStore(), LocalKeyService()
    store = EncryptingObjectStore(inner, ks, sf)
    obj = put(store, "originals/d1/1/abc", SECRET_TEXT)
    inner._objects[obj.key][0].data = inner._objects[obj.key][0].data[:-3]
    with pytest_.raises(JobFailed, match="integrity check"):
        read_checked(store, obj.key, obj.version_id, "original")
    assert uuid_


def test_a_page_image_written_encrypted_and_now_plain_is_refused() -> None:
    sf, ks = sqlite_sessions(), LocalKeyService()
    inner = InMemoryDerivedStore()
    d = EncryptingDerivedStore(inner, ks, sf)
    d.put("pages/v1/1.png", b"\x89PNG real" * 5, "image/png")
    inner.objects["pages/v1/1.png"] = b"FORGED-PLAINTEXT"
    with pytest.raises(envelope.IntegrityError_):
        d.read("pages/v1/1.png")


def test_a_page_image_rewritten_during_a_rotation_still_opens() -> None:
    from app.crypto.rotate import rotate_kek

    sf, ks = sqlite_sessions(), LocalKeyService()
    inner = InMemoryDerivedStore()
    d = EncryptingDerivedStore(inner, ks, sf)
    d.put("pages/v1/1.png", b"\x89PNG first" * 5, "image/png")
    with sf() as s, s.begin():
        from app.crypto.rotate import latest_rows

        rows = latest_rows(s)  # the rotation has read the rows ...
        d.put("pages/v1/1.png", b"\x89PNG second" * 5, "image/png")  # ... an OCR retry re-writes the image ...
        for row in rows:  # ... then the rotation saves its re-wrap of the first image's key as newest
            wrapped, version = ks.rewrap(row.wrapped_key)
            s.add(ObjectKey(bucket=row.bucket, object_key=row.object_key, version_id=row.version_id,
                            stored_key=row.stored_key, stored_version=row.stored_version, wrapped_key=wrapped,
                            kek_name=row.kek_name, kek_version=version, alg=row.alg,
                            ciphertext_sha256=row.ciphertext_sha256, ciphertext_size=row.ciphertext_size,
                            reason="rotated"))
    assert d.read("pages/v1/1.png") == b"\x89PNG second" * 5
    assert rotate_kek
