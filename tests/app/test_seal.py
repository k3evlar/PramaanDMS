"""Phase 19: intake seals and RFC 3161 time-stamps.

The time-stamp tokens come from the real local TSA code (docker/tsa/server.py), which calls the
`openssl` program, with certificates made by tools/setup_env.py. These tests are skipped when the
`openssl` program is not on the PATH (it is in the Docker image and in Git for Windows).
"""

from __future__ import annotations

import base64
import importlib.util
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from app.crypto.keys import SEAL_KEY_NAME, KeyError_, LocalKeyService
from app.crypto.models import KeyUsage
from app.seal import verify as sv
from app.seal.models import FAILED, STAMPED, Seal, SealTimestamp
from app.seal.record import build_record, canonical, record_sha256
from app.seal.service import TsaUnavailable, stamp_seal
from app.seal.tsa import TsaError, build_query, token_from_reply

from . import samples
from .conftest import Api

ROOT = Path(__file__).resolve().parents[2]
IO = ("io.a", "IO")


def find_openssl() -> str | None:
    """The openssl program: on the PATH, or in a usual Git for Windows folder (it is not always on the PATH)."""
    found = shutil.which("openssl")
    if found:
        return found
    for p in ("C:/Program Files/Git/mingw64/bin/openssl.exe", "C:/Program Files/Git/usr/bin/openssl.exe"):
        if Path(p).is_file():
            return p
    return None


OPENSSL = find_openssl()
needs_openssl = pytest.mark.skipif(OPENSSL is None, reason="the openssl program is not installed")


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


@pytest.fixture(scope="module")
def tsa(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """A local test TSA: certificates from setup_env, replies from the real server code."""
    root = tmp_path_factory.mktemp("tsa-root")
    setup_env = _load("setup_env_tool", ROOT / "tools" / "setup_env.py")
    assert setup_env.make_tsa(root) is True
    server = _load("tsa_server", ROOT / "docker" / "tsa" / "server.py")
    server.KEY_DIR = root / "docker/secrets/tsa/server"
    server.WORK = root / "work"
    server.OPENSSL = OPENSSL or "openssl"
    cnf = server.setup()

    def get_token(url: str, record_hash: str, **_: Any) -> bytes:
        if OPENSSL is None:
            pytest.skip("the openssl program is not installed")
        query, nonce = build_query(record_hash)
        return token_from_reply(server.reply(query, cnf), nonce)

    pub = root / "docker/secrets/tsa/public"
    return {"get_token": get_token, "public": pub, "tsa_pem": (pub / "tsa.pem").read_bytes(),
            "root_pem": (pub / "ca.pem").read_bytes(), "root": root, "server": server, "cnf": cnf}


def _signed_positions(token: bytes) -> list[int]:
    """Every byte position of the signed time-stamp data and of the signature inside a token."""
    from asn1crypto import cms

    sd = cms.ContentInfo.load(token)["content"]
    data = sd["encap_content_info"]["content"].contents
    sig = sd["signer_infos"][0]["signature"].native
    out: list[int] = []
    for blob in (data, sig):
        start = token.index(blob)
        out += list(range(start, start + len(blob)))
    return out


def _record(**kw: Any) -> dict[str, Any]:
    base = dict(document_id="d", version_id="v", version_no=1, case_id="c", sha256="a" * 64, size_bytes=10,
                media_type="application/pdf", uploader="io.a", uploaded_at="2026-01-01T00:00:00+00:00",
                bucket="b", object_key="k", storage_version="s1")
    base.update(kw)
    return build_record(**base)


# ---- pure checks ---------------------------------------------------------------------------

def test_a_valid_signature_verifies_and_one_changed_byte_fails() -> None:
    ks = LocalKeyService()
    rec = _record()
    sig, ver = ks.sign(SEAL_KEY_NAME, canonical(rec))
    keys = ks.public_keys(SEAL_KEY_NAME)
    assert sv.verify_signature(rec, sig, keys, ver).ok
    assert not sv.verify_signature({**rec, "size_bytes": 11}, sig, keys, ver).ok  # one field changed
    assert not sv.verify_signature({**rec, "uploader": "io.b"}, sig, keys, ver).ok
    raw = bytearray(base64.b64decode(sig))
    raw[0] ^= 1
    bad = base64.b64encode(bytes(raw)).decode()
    assert not sv.verify_signature(rec, bad, keys, ver).ok  # one changed byte in the signature
    assert not sv.verify_signature(rec, sig, keys, 9).ok  # unknown key version
    assert not sv.verify_signature(rec, "not base64!", keys, ver).ok  # garbage does not crash


def test_every_byte_of_the_canonical_record_is_covered() -> None:
    ks = LocalKeyService()
    rec = _record()
    sig, ver = ks.sign(SEAL_KEY_NAME, canonical(rec))
    keys = ks.public_keys(SEAL_KEY_NAME)
    text = canonical(rec).decode()
    for i in range(0, len(text), 7):  # change one character at a time, across the whole record
        changed = text[:i] + ("0" if text[i] != "0" else "1") + text[i + 1:]
        try:
            other = json.loads(changed)
        except ValueError:
            continue
        assert not sv.verify_signature(other, sig, keys, ver).ok, i


@needs_openssl
def test_a_token_verifies_against_the_tsa_certificate(tsa: dict[str, Any]) -> None:
    h = record_sha256(_record())
    token = tsa["get_token"]("", h)
    r = sv.verify_token(token, h, tsa_cert_pem=tsa["tsa_pem"], root_pem=tsa["root_pem"])
    assert r.ok, r.reasons
    assert r.gen_time is not None and r.tsa_cert_sha256 and len(r.tsa_cert_sha256) == 64
    # without the root, the TSA certificate is pinned and the check still passes
    assert sv.verify_token(token, h, tsa_cert_pem=tsa["tsa_pem"]).ok


@needs_openssl
def test_a_token_fails_for_another_record_another_certificate_or_a_changed_byte(tsa: dict[str, Any]) -> None:
    h = record_sha256(_record())
    token = tsa["get_token"]("", h)
    other = record_sha256(_record(size_bytes=11))
    r = sv.verify_token(token, other, tsa_cert_pem=tsa["tsa_pem"])
    assert not r.ok and any("different record" in x for x in r.reasons)
    # another TSA's certificate
    setup_env = _load("setup_env_tool2", ROOT / "tools" / "setup_env.py")
    root2 = tsa["root"] / "second"
    setup_env.make_tsa(root2)
    pem2 = (root2 / "docker/secrets/tsa/public/tsa.pem").read_bytes()
    assert not sv.verify_token(token, h, tsa_cert_pem=pem2).ok
    # the right TSA certificate but a root that did not sign it
    ca2 = (root2 / "docker/secrets/tsa/public/ca.pem").read_bytes()
    r = sv.verify_token(token, h, tsa_cert_pem=tsa["tsa_pem"], root_pem=ca2)
    assert not r.ok and any("root certificate" in x for x in r.reasons)
    # one changed byte in what the TSA signed (the time-stamp data) or in its signature: never verifies.
    # (Bytes outside those, such as the certificates copied into the token, are not covered by the
    # signature; the verifier uses the TSA certificate it was given, not the copy in the token.)
    for i in _signed_positions(token):
        raw = bytearray(token)
        raw[i] ^= 1
        assert not sv.verify_token(bytes(raw), h, tsa_cert_pem=tsa["tsa_pem"], root_pem=tsa["root_pem"]).ok, i


@needs_openssl
def test_the_tsa_refuses_junk_and_the_reply_parser_refuses_a_bad_status(tsa: dict[str, Any]) -> None:
    junk = tsa["server"].reply(b"not a time-stamp request", tsa["cnf"])  # OpenSSL answers with a "rejected" reply
    with pytest.raises(TsaError, match="refused"):
        token_from_reply(junk)
    with pytest.raises(TsaError):
        token_from_reply(b"junk")
    q, nonce = build_query("ab" * 32)
    good = tsa["server"].reply(q, tsa["cnf"])
    with pytest.raises(TsaError):
        token_from_reply(good, nonce + 1)  # a reply for another request (nonce)


def test_the_tsa_client_does_not_follow_redirects_and_refuses_odd_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from app.seal.tsa import request_token

    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        if req.url.path == "/tsr":
            return httpx.Response(302, headers={"Location": "http://elsewhere.invalid/x"})
        return httpx.Response(200, content=b"not a reply")

    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    with pytest.raises(TsaError, match="302"):
        request_token("http://tsa.invalid/tsr", "ab" * 32)
    assert seen == ["http://tsa.invalid/tsr"]  # the redirect target was never contacted
    with pytest.raises(TsaError, match="could not be read"):
        request_token("http://tsa.invalid/ok", "ab" * 32)


# ---- intake, endpoint, worker --------------------------------------------------------------

@pytest.fixture
def world(make_api, tsa: dict[str, Any]) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    ks = LocalKeyService()
    api: Api = make_api(seal_at_intake=True, key_service=ks, tsa_cert_dir=str(tsa["public"]),
                        auth_secret_key="test-only-auth-key-" + "x" * 32)
    api.account(*IO)
    api.account("sho.a", "SUPERVISOR")
    api.account("clerk.a", "CLERK")
    api.account("aud.a", "AUDITOR")
    case = api.client.post("/cases", json={"title": "Seal case"}, headers=api.as_user(*IO)).json()["id"]
    return {"api": api, "ks": ks, "case": case, "tsa": tsa}


def upload(w: dict[str, Any], title: str = "FIR 1/2026", pages: int = 1) -> dict[str, Any]:
    api: Api = w["api"]
    r = api.client.post(f"/cases/{w['case']}/documents", headers=api.as_user(*IO),
                        data={"doc_type": "FIR", "title": title},
                        files={"file": ("fir.pdf", samples.pdf(pages), "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()


def seal_of(w: dict[str, Any], doc: str, n: int = 1, who: tuple[str, str] = IO) -> dict[str, Any]:
    api: Api = w["api"]
    r = api.client.get(f"/documents/{doc}/versions/{n}/seal", headers=api.as_user(*who))
    assert r.status_code == 200, r.text
    return r.json()


def stamp(w: dict[str, Any], seal_id: uuid.UUID) -> str:
    api: Api = w["api"]
    return stamp_seal(seal_id, api.sf, api.client.app.state.settings, get_token=w["tsa"]["get_token"])  # type: ignore[attr-defined]


def test_a_new_document_gets_a_signed_record_and_waits_for_its_time_stamp(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    assert len(api.seal_queued) == 1  # the time-stamp job was queued after the commit
    s = seal_of(world, up["document_id"])
    assert s["sealed"] is True and s["signature_check"] == {"ok": True, "reasons": []}
    r = s["record"]
    assert r["schema"] == "pramaan.intake-seal.v1" and r["sha256"] == up["sha256"] and r["version_id"] == up["version_id"]
    assert r["size_bytes"] == up["size_bytes"] and r["uploader"] == "io.a" and r["case_id"] == world["case"]
    assert set(r["storage"]) == {"bucket", "object_key", "version_id"}
    assert s["key"] == {"name": "pramaan-seal", "version": 1} and s["record_sha256"] == record_sha256(r)
    assert s["timestamp"]["status"] == "pending" and "local test TSA" in s["timestamp"]["tsa"]
    # custody log and key-use log
    assert [e.event_type for e in api.events() if e.event_type.startswith("seal.")] == ["seal.created", "seal.viewed"]
    with api.sf() as db:
        sign = db.scalars(select(KeyUsage).where(KeyUsage.operation == "sign")).one()
        assert sign.key_name == "pramaan-seal" and sign.purpose == "seal" and sign.actor == "io.a"
    # no document content in the record
    assert "FIR 1/2026" not in json.dumps(s)


def test_the_time_stamp_is_stored_after_the_worker_runs_and_checked_live(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    assert stamp(world, api.seal_queued[0]) == "stamped"
    assert stamp(world, api.seal_queued[0]) == "already"  # safe to run again
    s = seal_of(world, up["document_id"])
    ts = s["timestamp"]
    assert ts["status"] == "stamped" and ts["check"] == {"ok": True, "reasons": [], "certificate_available": True}
    assert ts["gen_time"] and "local test TSA, not a trusted authority" in ts["tsa"]
    assert [e.event_type for e in api.events("seal.timestamped")] == ["seal.timestamped"]
    with api.sf() as db:
        row = db.scalars(select(SealTimestamp).where(SealTimestamp.status == STAMPED)).one()
        assert row.token and row.gen_time and len(row.tsa_cert_sha256) == 64
        assert db.scalar(select(Seal.id)) == api.seal_queued[0]


def test_a_down_tsa_leaves_the_seal_pending_and_a_later_run_stamps_it(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)

    def down(url: str, h: str, **_: Any) -> bytes:
        raise TsaError("the TSA could not be reached")

    settings = api.client.app.state.settings  # type: ignore[attr-defined]
    for _ in range(2):
        with pytest.raises(TsaUnavailable):
            stamp_seal(api.seal_queued[0], api.sf, settings, get_token=down)
    s = seal_of(world, up["document_id"])
    assert s["timestamp"]["status"] == "pending" and s["timestamp"]["attempts"] == 2
    assert s["timestamp"]["last_error"] == "the TSA could not be reached"
    assert s["signature_check"]["ok"] is True  # the signature does not wait for the time-stamp
    assert stamp(world, api.seal_queued[0]) == "stamped"
    assert seal_of(world, up["document_id"])["timestamp"]["status"] == "stamped"
    with api.sf() as db:  # the attempts stay as rows: two failed, one stamped
        assert sorted(r.status for r in db.scalars(select(SealTimestamp))) == [FAILED, FAILED, STAMPED]


def test_a_reply_that_does_not_verify_is_not_stored(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    other = upload(world, "FIR 2/2026", 2)

    def for_another_record(url: str, h: str, **_: Any) -> bytes:  # a valid token, but for a different hash
        return world["tsa"]["get_token"](url, "cd" * 32)

    assert stamp_seal(api.seal_queued[0], api.sf, api.client.app.state.settings,  # type: ignore[attr-defined]
                      get_token=for_another_record) == "failed"
    s = seal_of(world, up["document_id"])
    assert s["timestamp"]["status"] == "pending" and "did not verify" in s["timestamp"]["last_error"]
    assert seal_of(world, other["document_id"])["timestamp"]["status"] == "pending"


def test_without_the_tsa_certificate_nothing_is_stored(world: dict[str, Any], tmp_path: Path) -> None:
    api: Api = world["api"]
    upload(world)
    settings = api.client.app.state.settings.model_copy(update={"tsa_cert_dir": str(tmp_path)})  # type: ignore[attr-defined]
    assert stamp_seal(api.seal_queued[0], api.sf, settings, get_token=world["tsa"]["get_token"]) == "failed"
    with api.sf() as db:
        assert db.scalars(select(SealTimestamp.status)).all() == [FAILED]


def test_a_changed_seal_is_detected_by_the_live_check(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    stamp(world, api.seal_queued[0])
    with api.sf() as db, db.begin():  # someone with database access edits the stored record
        seal = db.scalar(select(Seal))
        seal.record = {**seal.record, "size_bytes": seal.record["size_bytes"] + 1}
    s = seal_of(world, up["document_id"])
    assert s["signature_check"]["ok"] is False and "does not match" in s["signature_check"]["reasons"][0]
    with api.sf() as db, db.begin():  # a changed signature
        seal = db.scalar(select(Seal))
        seal.record = {**seal.record, "size_bytes": seal.record["size_bytes"] - 1}
        raw = bytearray(base64.b64decode(seal.signature))
        raw[5] ^= 1
        seal.signature = base64.b64encode(bytes(raw)).decode()
    assert seal_of(world, up["document_id"])["signature_check"]["ok"] is False
    with api.sf() as db, db.begin():  # a seal that is signed correctly for a different file than the stored one
        seal = db.scalar(select(Seal))
        rec = {**seal.record, "sha256": "e" * 64}
        sig, ver = world["ks"].sign(SEAL_KEY_NAME, canonical(rec))
        seal.record, seal.signature, seal.key_version = rec, sig, ver
    r = seal_of(world, up["document_id"])
    assert r["signature_check"]["ok"] is False and "stored version" in r["signature_check"]["reasons"][0]


def test_a_changed_time_stamp_token_is_detected_by_the_live_check(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    stamp(world, api.seal_queued[0])
    with api.sf() as db, db.begin():
        row = db.scalar(select(SealTimestamp).where(SealTimestamp.status == STAMPED))
        raw = bytearray(base64.b64decode(row.token))
        raw[_signed_positions(bytes(raw))[0] + 5] ^= 1
        row.token = base64.b64encode(bytes(raw)).decode()
    ts = seal_of(world, up["document_id"])["timestamp"]
    assert ts["status"] == "stamped" and ts["check"]["ok"] is False and ts["check"]["reasons"]


def test_a_new_version_is_sealed_too_and_each_version_has_one_seal(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    r = api.client.post(f"/documents/{up['document_id']}/versions", headers=api.as_user(*IO),
                        data={"reason": "Clearer scan received"},
                        files={"file": ("fir.pdf", samples.pdf(2), "application/pdf")})
    assert r.status_code == 201, r.text
    s1, s2 = seal_of(world, up["document_id"], 1), seal_of(world, up["document_id"], 2)
    assert s1["record"]["version_no"] == 1 and s2["record"]["version_no"] == 2
    assert s2["record"]["version_id"] == r.json()["version_id"] and s2["signature_check"]["ok"]
    assert len(api.seal_queued) == 2
    with api.sf() as db:
        from sqlalchemy.exc import IntegrityError
        v = db.scalar(select(Seal)).document_version_id
    with api.sf() as db, pytest.raises(IntegrityError), db.begin():
        db.add(Seal(document_version_id=v, record={}, record_sha256="0" * 64, signature="x", algorithm="Ed25519",
                    key_name="k", key_version=1))


def test_if_signing_fails_the_upload_fails_and_the_stored_file_is_recorded(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    ks: LocalKeyService = world["ks"]

    def broken(key_name: str, message: bytes) -> tuple[str, int]:
        raise KeyError_("key service unreachable")

    ks.sign = broken  # type: ignore[method-assign]
    r = api.client.post(f"/cases/{world['case']}/documents", headers=api.as_user(*IO),
                        data={"doc_type": "FIR", "title": "FIR 9/2026"},
                        files={"file": ("fir.pdf", samples.pdf(), "application/pdf")})
    assert r.status_code == 503 and r.json()["error"] == "sealing_unavailable"
    assert api.client.get(f"/cases/{world['case']}/documents", headers=api.as_user(*IO)).json() == []
    assert len(api.events("storage.orphaned")) == 1  # the locked object is accounted for (D83)
    with api.sf() as db:
        assert db.scalar(select(Seal.id)) is None
    assert api.seal_queued == []


def test_a_failure_to_queue_does_not_undo_the_upload(make_api, tsa: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api(seal_at_intake=True, key_service=LocalKeyService(), tsa_cert_dir=str(tsa["public"]))
    api.client.app.state.enqueue_seal = lambda _: (_ for _ in ()).throw(RuntimeError("queue down"))  # type: ignore[attr-defined]
    case = api.client.post("/cases", json={"title": "Queue down"}, headers=api.as_user(*IO)).json()["id"]
    r = api.client.post(f"/cases/{case}/documents", headers=api.as_user(*IO), data={"doc_type": "FIR", "title": "FIR 3/2026"},
                        files={"file": ("fir.pdf", samples.pdf(), "application/pdf")})
    assert r.status_code == 201, r.text
    s = api.client.get(f"/documents/{r.json()['document_id']}/versions/1/seal", headers=api.as_user(*IO)).json()
    assert s["sealed"] is True and s["timestamp"]["status"] == "pending"
    from app.seal.service import pending_seal_ids
    assert len(pending_seal_ids(api.sf)) == 1  # what `python -m app.seal.requeue` would queue


def test_a_document_stored_before_sealing_says_so(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api()  # sealing off: as if stored before this phase
    case = api.client.post("/cases", json={"title": "Old case"}, headers=api.as_user(*IO)).json()["id"]
    r = api.client.post(f"/cases/{case}/documents", headers=api.as_user(*IO), data={"doc_type": "FIR", "title": "FIR 4/2026"},
                        files={"file": ("fir.pdf", samples.pdf(), "application/pdf")})
    s = api.client.get(f"/documents/{r.json()['document_id']}/versions/1/seal", headers=api.as_user(*IO)).json()
    assert s == {"sealed": False, "status": "not_sealed", "message": "Not sealed (stored before sealing existed)"}


def test_only_case_members_with_a_read_role_see_a_seal(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    up = upload(world)
    url = f"/documents/{up['document_id']}/versions/1/seal"
    for user, role in (("sho.a", "SUPERVISOR"), ("clerk.a", "CLERK")):
        api.client.post(f"/cases/{world['case']}/members", json={"user_id": user, "role": role},
                        headers=api.as_user(*IO))
        assert api.client.get(url, headers=api.as_user(user, role)).status_code == 200
    api.client.post(f"/cases/{world['case']}/members", json={"user_id": "aud.a", "role": "AUDITOR"},
                    headers=api.as_user(*IO))
    assert api.client.get(url, headers=api.as_user("aud.a", "AUDITOR")).status_code == 403
    assert api.client.get(url, headers=api.as_user("adm.a", "ADMIN")).status_code == 403
    assert api.client.get(url, headers=api.as_user("io.other", "IO")).status_code == 403
    assert api.client.get(f"/documents/{up['document_id']}/versions/7/seal", headers=api.as_user(*IO)).status_code == 404
    assert api.client.get(f"/documents/{uuid.uuid4()}/versions/1/seal", headers=api.as_user(*IO)).status_code == 404
    assert api.client.get(url).status_code == 401


def test_public_keys_need_no_sign_in_and_hold_no_private_data(world: dict[str, Any], make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = world["api"]
    r = api.client.get("/seal/public-keys")  # no headers: no sign-in
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["seal_key"]["name"] == "pramaan-seal" and body["seal_key"]["algorithm"] == "Ed25519"
    assert body["seal_key"]["versions"][0]["version"] == 1
    assert body["seal_key"]["versions"][0]["public_key_pem"].startswith("-----BEGIN PUBLIC KEY-----")
    assert "local test TSA, not a trusted authority" in body["tsa"]["name"]
    assert body["tsa"]["certificate_pem"].startswith("-----BEGIN CERTIFICATE-----")
    assert "PRIVATE" not in r.text
    assert make_api().client.get("/seal/public-keys").status_code == 503  # sealing off


def test_the_offline_tool_passes_a_good_seal_and_fails_a_changed_one(world: dict[str, Any], tmp_path: Path,
                                                                     capsys: pytest.CaptureFixture[str]) -> None:
    api: Api = world["api"]
    up = upload(world)
    stamp(world, api.seal_queued[0])
    seal = seal_of(world, up["document_id"])
    keys = api.client.get("/seal/public-keys").json()
    (tmp_path / "seal.json").write_text(json.dumps(seal), encoding="utf-8")
    (tmp_path / "key.pem").write_text(keys["seal_key"]["versions"][0]["public_key_pem"], encoding="utf-8")
    (tmp_path / "tsa.pem").write_text(keys["tsa"]["certificate_pem"], encoding="utf-8")
    (tmp_path / "ca.pem").write_text(keys["tsa"]["root_certificate_pem"], encoding="utf-8")
    tool = _load("verify_seal_tool", ROOT / "tools" / "verify_seal.py")
    args = ["--seal", str(tmp_path / "seal.json"), "--public-key", str(tmp_path / "key.pem"),
            "--tsa-cert", str(tmp_path / "tsa.pem"), "--root-cert", str(tmp_path / "ca.pem")]
    assert tool.run(args) == 0
    out = capsys.readouterr().out
    assert "signature OK" in out and "time-stamp OK" in out and "not from a trusted authority" in out and out.strip().endswith("OK")
    # the separate-files form
    (tmp_path / "record.json").write_text(json.dumps(seal["record"]), encoding="utf-8")
    (tmp_path / "token.b64").write_text(seal["timestamp"]["token"], encoding="utf-8")
    assert tool.run(["--record", str(tmp_path / "record.json"), "--signature", seal["signature"],
                     "--public-key", str(tmp_path / "key.pem"), "--token", str(tmp_path / "token.b64"),
                     "--tsa-cert", str(tmp_path / "tsa.pem")]) == 0
    capsys.readouterr()
    # one changed byte in the record
    bad = {**seal, "record": {**seal["record"], "size_bytes": seal["record"]["size_bytes"] + 1}}
    (tmp_path / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
    assert tool.run(["--seal", str(tmp_path / "bad.json"), "--public-key", str(tmp_path / "key.pem")]) == 1
    assert "FAILED" in capsys.readouterr().out
    # a good signature but a token for another record
    other = {**seal, "record": {**seal["record"], "uploader": "io.b"}}
    sig, _ = world["ks"].sign(SEAL_KEY_NAME, canonical(other["record"]))
    other["signature"] = sig
    (tmp_path / "other.json").write_text(json.dumps(other), encoding="utf-8")
    assert tool.run(["--seal", str(tmp_path / "other.json"), "--public-key", str(tmp_path / "key.pem"),
                     "--tsa-cert", str(tmp_path / "tsa.pem")]) == 1
    assert "different record" in capsys.readouterr().out
    assert tool.run(["--seal", str(tmp_path / "nothing.json"), "--public-key", str(tmp_path / "key.pem")]) == 1


def test_the_offline_tool_works_as_a_fresh_program(world: dict[str, Any], tmp_path: Path) -> None:
    """Run as its own process, with nothing else imported (a missing import once hid here)."""
    import subprocess
    import sys

    api: Api = world["api"]
    up = upload(world)
    stamp(world, api.seal_queued[0])
    seal = seal_of(world, up["document_id"])
    keys = api.client.get("/seal/public-keys").json()
    (tmp_path / "seal.json").write_text(json.dumps(seal), encoding="utf-8")
    (tmp_path / "key.pem").write_text(keys["seal_key"]["versions"][0]["public_key_pem"], encoding="utf-8")
    (tmp_path / "tsa.pem").write_text(keys["tsa"]["certificate_pem"], encoding="utf-8")
    cmd = [sys.executable, "-I", str(ROOT / "tools" / "verify_seal.py"), "--seal", str(tmp_path / "seal.json"),
           "--public-key", str(tmp_path / "key.pem"), "--tsa-cert", str(tmp_path / "tsa.pem")]
    good = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    assert good.returncode == 0 and good.stdout.strip().endswith("OK"), good.stdout + good.stderr
    bad_seal = {**seal, "record": {**seal["record"], "uploader": "io.b"}}
    (tmp_path / "bad.json").write_text(json.dumps(bad_seal), encoding="utf-8")
    bad = subprocess.run([*cmd[:4], str(tmp_path / "bad.json"), *cmd[5:]], capture_output=True, text=True, cwd=ROOT)
    assert bad.returncode == 1 and "FAILED" in bad.stdout


# ---- rotation, fingerprints ----------------------------------------------------------------

def test_rotating_the_seal_key_needs_two_people_and_old_seals_still_verify(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    admin, sho = api.as_user("adm.a", "ADMIN"), api.as_user("sho.a", "SUPERVISOR")
    api.account("adm.a", "ADMIN")
    up = upload(world)
    old = seal_of(world, up["document_id"])
    ask = {"action": "key.rotate", "target": "pramaan-seal", "reason": "Yearly rotation of the seal signing key"}
    assert api.client.post("/approvals", json={**ask, "target": "pramaan-other"}, headers=admin).status_code == 422
    rid = api.client.post("/approvals", json=ask, headers=admin).json()["id"]
    assert api.client.post(f"/approvals/{rid}/approve", json={}, headers=admin).status_code == 403  # not alone
    assert api.client.post(f"/approvals/{rid}/approve", json={}, headers=sho).status_code == 200
    r = api.client.post(f"/approvals/{rid}/execute", json={}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["key"] == "pramaan-seal" and r.json()["result"]["new_version"] == 2
    assert seal_of(world, up["document_id"])["signature_check"]["ok"] is True  # old seal, old key version
    new = seal_of(world, upload(world, "FIR 5/2026")["document_id"])
    assert new["key"]["version"] == 2 and new["signature_check"]["ok"] is True
    assert old["key"]["version"] == 1
    keys = api.client.get("/seal/public-keys").json()["seal_key"]["versions"]
    assert [k["version"] for k in keys] == [1, 2]
    ev = api.events("key.rotated")
    assert len(ev) == 1 and ev[0].details["key"] == "pramaan-seal" and ev[0].details["approved_by"] == "sho.a"
    with api.sf() as db:
        assert db.scalars(select(KeyUsage).where(KeyUsage.operation == "rotate", KeyUsage.key_name == "pramaan-seal")).one()


def test_the_fingerprint_record_is_signed_like_the_other_kind(make_api) -> None:  # type: ignore[no-untyped-def]
    """Kind F is signed with the record signing key (kind LH2 already was)."""
    from app.evidence.models import Fingerprint
    from app.legalhash.models import FieldMap
    from app.legalhash.derived import InMemoryDerivedStore
    from app.legalhash.ocr_task import run_job
    from app.legalhash.runtime import check_fingerprint_v2

    from .test_ocr_jobs import FIELD_KEY, FirEngine, ask, uploaded

    api: Api = make_api()
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    run_job(uuid.UUID(job), api.sf, api.store, InMemoryDerivedStore(), get_engine=lambda name: FirEngine(),
            get_orientation=None, field_key=FIELD_KEY, record_secret="test-only-record-secret-0123456789")
    with api.sf() as s:
        fp = s.scalar(select(Fingerprint).where(Fingerprint.kind == "F"))
        assert s.scalar(select(FieldMap.id)) is not None
        assert fp.record["algorithm"] == "Ed25519" and fp.record["record"]["part"] == "F"
        assert check_fingerprint_v2(fp.record)
        fp.record["record"]["fields"][0]["fp"] = "0" * 64  # one changed value
        assert not check_fingerprint_v2(fp.record)
