"""M4 review fixes for seals: the live check uses the TSA certificate that signed the token (finding 6) and
compares the bucket and storage version too (finding 8)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from sqlalchemy import select

import tools.setup_env as setup_env
from app.evidence.models import StorageObject
from app.seal.models import STAMPED, SealTimestamp
from app.seal.service import find_tsa_certs

from .conftest import Api
from .test_seal import seal_of, stamp, tsa, upload, world  # noqa: F401  (fixtures and helpers)


def _sha(pem: bytes) -> str:
    return hashlib.sha256(x509.load_pem_x509_certificate(pem).public_bytes(Encoding.DER)).hexdigest()


def _use_cert_dir(api: Api, folder: Path) -> None:
    settings = api.client.app.state.settings  # type: ignore[attr-defined]
    api.client.app.state.settings = settings.model_copy(update={"tsa_cert_dir": str(folder)})  # type: ignore[attr-defined]


def _stamped_world(world: dict[str, Any], tmp_path: Path) -> tuple[str, Path]:
    """A stamped seal, with the API reading TSA certificates from a copy of the folder in `tmp_path`."""
    api: Api = world["api"]
    up = upload(world)
    assert stamp(world, api.seal_queued[0]) == "stamped"
    folder = tmp_path / "tsa_public"
    shutil.copytree(world["tsa"]["public"], folder)
    _use_cert_dir(api, folder)
    assert seal_of(world, up["document_id"])["timestamp"]["check"]["ok"] is True
    return up["document_id"], folder


def _rotate(folder: Path, tmp_path: Path, *, keep_old: bool) -> str:
    """Put a different TSA certificate in `folder`, as setup_env --force does. Returns the old certificate's hash."""
    old = _sha((folder / "tsa.pem").read_bytes())
    fresh = tmp_path / "fresh_root"
    setup_env.make_tsa(fresh)
    new_public = fresh / "docker/secrets/tsa/public"
    if keep_old:
        setup_env.keep_known_tsa_certs(folder)
    else:
        shutil.rmtree(folder / "known", ignore_errors=True)  # no copy of the old certificate anywhere
    for name in ("tsa.pem", "ca.pem"):
        shutil.copy(new_public / name, folder / name)
    assert _sha((folder / "tsa.pem").read_bytes()) != old
    return old


# ---- finding 6 ---------------------------------------------------------------------------------

def test_an_old_token_still_verifies_after_the_tsa_certificate_is_replaced(world: dict[str, Any], tmp_path: Path) -> None:
    doc, folder = _stamped_world(world, tmp_path)
    old = _rotate(folder, tmp_path, keep_old=True)
    assert (folder / "known" / f"{old}.pem").is_file() and (folder / "known" / f"{old}.root.pem").is_file()
    ts = seal_of(world, doc)["timestamp"]
    assert ts["status"] == "stamped" and ts["check"]["ok"] is True, ts["check"]  # the old certificate is found by its hash
    assert ts["tsa_certificate_sha256"] == old


def test_an_unknown_tsa_certificate_is_reported_as_not_available_not_as_a_failed_check(world: dict[str, Any],
                                                                                       tmp_path: Path) -> None:
    doc, folder = _stamped_world(world, tmp_path)
    _rotate(folder, tmp_path, keep_old=False)
    check = seal_of(world, doc)["timestamp"]["check"]
    assert check["ok"] is False and check["certificate_available"] is False
    assert "TSA certificate not available" in check["reasons"][0] and "fail" not in check["reasons"][0].lower()


def test_a_changed_token_is_still_a_failed_check_when_its_certificate_is_known(world: dict[str, Any],
                                                                              tmp_path: Path) -> None:
    import base64

    from .test_seal import _signed_positions

    doc, _ = _stamped_world(world, tmp_path)
    api: Api = world["api"]
    with api.sf() as db, db.begin():
        row = db.scalar(select(SealTimestamp).where(SealTimestamp.status == STAMPED))
        raw = bytearray(base64.b64decode(row.token))
        raw[_signed_positions(bytes(raw))[0] + 5] ^= 1
        row.token = base64.b64encode(bytes(raw)).decode()
    check = seal_of(world, doc)["timestamp"]["check"]
    assert check["ok"] is False and check["certificate_available"] is True


def test_setup_env_keeps_old_public_tsa_certificates_named_by_hash(tmp_path: Path) -> None:
    assert setup_env.make_tsa(tmp_path) is True
    public = tmp_path / "docker/secrets/tsa/public"
    first = (public / "tsa.pem").read_bytes()
    first_root = (public / "ca.pem").read_bytes()
    assert setup_env.make_tsa(tmp_path, replace=True) is True  # what --force does
    assert (public / "tsa.pem").read_bytes() != first
    assert (public / "known" / f"{_sha(first)}.pem").read_bytes() == first
    assert (public / "known" / f"{_sha(first)}.root.pem").read_bytes() == first_root
    assert (public / "known" / f"{_sha((public / 'tsa.pem').read_bytes())}.pem").is_file()
    assert len(list((public / "known").glob("*.pem"))) == 4  # two certificates and their two roots


def test_find_tsa_certs_matches_by_hash(world: dict[str, Any], tmp_path: Path) -> None:
    api: Api = world["api"]
    _, folder = _stamped_world(world, tmp_path)
    settings = api.client.app.state.settings  # type: ignore[attr-defined]
    cur = _sha((folder / "tsa.pem").read_bytes())
    assert find_tsa_certs(settings, cur) is not None
    assert find_tsa_certs(settings, "0" * 64) is None


# ---- finding 8 ---------------------------------------------------------------------------------

def test_the_live_check_notices_a_changed_bucket_or_storage_version(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    assert seal_of(world, up["document_id"])["signature_check"]["ok"] is True
    for column, value in (("bucket", "another-bucket"), ("version_id", "some-other-version")):
        with api.sf() as db, db.begin():
            so = db.scalars(select(StorageObject)).one()
            before = getattr(so, column)
            setattr(so, column, value)
        r = seal_of(world, up["document_id"])["signature_check"]
        assert r["ok"] is False and "stored version" in r["reasons"][0], column
        with api.sf() as db, db.begin():
            setattr(db.scalars(select(StorageObject)).one(), column, before)
        assert seal_of(world, up["document_id"])["signature_check"]["ok"] is True
