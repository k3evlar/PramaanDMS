"""Phase 23: QR-sealed copies and the public check page.

The original is a synthetic page read by a fixed fake engine (as in test_verify_api); the QR is the real one:
written by segno, drawn onto a PDF by pypdfium2, read back by OpenCV. The real OCR and Legal Hash run on a dataset
document in tests/app/test_qr_copy_real.py.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from app.crypto.keys import SEAL_KEY_NAME, LocalKeyService
from app.evidence.models import StorageObject
from app.legalhash.models import DONE
from app.verify import qr
from app.verify.copies_models import PublicCheck, PublicCheckResult, QrCopy
from app.verify.public import MESSAGES, REFUSALS
from app.verify.public_task import run_public_check

from .conftest import Api
from .test_intake_api import add, new_case, upload
from .test_ocr_jobs import FIELD_KEY, FirEngine, run_with_key
from .test_verify_api import ORIGINAL, LinesEngine

IO = ("io.sharma", "IO")
SHO = ("sho.a", "SUPERVISOR")
CLERK = ("clerk.a", "CLERK")
AUDITOR = ("aud.a", "AUDITOR")
OUTSIDER = ("io.other", "IO")
ROOT = Path(__file__).resolve().parents[2]
FIELDS_AND_VALUES = ("fir_number", "district", "property_value", "chandoli", "0142/2026", "45,000", "45000")


@pytest.fixture(autouse=True)
def _insert_only_tables_are_never_updated():  # type: ignore[no-untyped-def]
    """PostgreSQL takes UPDATE away from the app role on these tables (migration 0016), but SQLite does not: this
    fails any test in this file in which a row of one of them is changed after it was added (it did once: the first
    run on the real stack answered 500)."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    from app.verify.copies_models import PublicCheck, PublicCheckResult, QrCopy, QrCopyDecision, QrCopyRequest

    guarded = (QrCopy, QrCopyRequest, QrCopyDecision, PublicCheck, PublicCheckResult)

    def check(session, *_):  # type: ignore[no-untyped-def]
        changed = [o for o in session.dirty if isinstance(o, guarded) and session.is_modified(o)]
        assert not changed, f"an insert-only row was changed: {changed}"

    event.listen(Session, "before_flush", check)
    yield
    event.remove(Session, "before_flush", check)


@dataclass
class World:
    api: Api
    ks: LocalKeyService
    case_id: str
    doc: str


@pytest.fixture
def world(make_api) -> World:  # type: ignore[no-untyped-def]
    ks = LocalKeyService()
    api = make_api(key_service=ks, seal_at_intake=True, auth_secret_key="test-only-auth-key-" + "x" * 32,
                   max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000, public_checks_per_minute=600,
                   public_max_upload_bytes=2 * 1024 * 1024)
    case_id = new_case(api, IO)
    add(api, case_id, *SHO)
    add(api, case_id, *CLERK)
    add(api, case_id, *AUDITOR)
    r = upload(api, case_id, ORIGINAL, name="fir.png")
    assert r.status_code == 201, r.text
    doc = r.json()["document_id"]
    job = api.client.post(f"/documents/{doc}/versions/1/ocr", headers=api.as_user(*IO)).json()["job_id"]
    assert run_with_key(api, job) == DONE
    return World(api, ks, case_id, doc)


def issue(w: World, user: tuple[str, str] = SHO, reason: str = "Copy for the court file") -> Any:
    return w.api.client.post(f"/documents/{w.doc}/versions/1/qr-copies", headers=w.api.as_user(*user),
                             json={"reason": reason})


def issued_pdf(w: World) -> tuple[str, bytes]:
    r = issue(w)
    assert r.status_code == 201, r.text
    copy_id = r.json()["copy_id"]
    d = w.api.client.get(f"/qr-copies/{copy_id}/download", headers=w.api.as_user(*CLERK))
    assert d.status_code == 200, d.text
    return copy_id, d.content


def send_public(w: World, data: bytes, name: str = "copy.pdf", media: str = "application/pdf") -> Any:
    return w.api.client.post("/public/checks", files=[("files", (name, data, media))])


def work_public(w: World, engine: Any = None) -> str:
    return run_public_check(w.api.public_queued.pop(0), w.api.sf, w.api.store, w.api.scratch,
                            lambda: w.ks.public_keys(SEAL_KEY_NAME), FIELD_KEY, "abc123",
                            get_engine=lambda name: engine or FirEngine(), get_orientation=None)


def check(w: World, data: bytes, engine: Any = None, **kw: Any) -> dict[str, Any]:
    r = send_public(w, data, **kw)
    assert r.status_code == 202, r.text
    token = r.json()["token"]
    work_public(w, engine)
    s = w.api.client.get(f"/public/checks/{token}")
    assert s.status_code == 200, s.text
    return s.json()


def pdf_with_payload(text: str, copy_id: str = "QC-ABCD-EFGH") -> bytes:
    return qr.stamp_pdf(ORIGINAL, "image/png", text, copy_id, "2026-11-27")


# ---- the QR itself ---------------------------------------------------------------------------------------------

def test_the_payload_is_compact_and_scannable() -> None:
    ks = LocalKeyService()
    p, _ = qr.sign(ks, SEAL_KEY_NAME, qr.new_copy_id(), uuid.uuid4(), 3, hashlib.sha256(b"x").hexdigest())
    text = p.text()
    assert re.fullmatch(r"[A-Z0-9.\-]+", text) and len(text) < 200  # alphanumeric mode, one short line
    assert qr.qr_version(text) <= 9  # at most 53 x 53 modules: about 0.6 mm a module in 32 mm
    assert qr.parse(text) == p and qr.check_signature(p, ks.public_keys(SEAL_KEY_NAME))


def test_the_signed_text_is_domain_separated_from_a_seal() -> None:
    msg = qr.message_for("QC-ABCD-EFGH", uuid.uuid4(), 1, "ab" * 32)
    assert msg.startswith(b"pramaan-qr-copy-v1\n") and not msg.startswith(b"{")  # a seal signs canonical JSON


@pytest.mark.parametrize("text", ["", "PRM-QR1", "PRM-CAP1|abc|1", "http://example.com/x", "PRM-QR1.QC-ABCD-EFGH.A.1.B.1.C",
                                  "prm-qr1.QC-ABCD-EFGH", "x" * 500])
def test_anything_else_is_not_a_payload(text: str) -> None:
    assert qr.parse(text) is None


# ---- issuing, requests, roles ---------------------------------------------------------------------------------

def test_a_supervisor_issues_a_copy_and_it_is_a_custody_event(world: World) -> None:
    r = issue(world)
    assert r.status_code == 201, r.text
    out = r.json()
    assert re.fullmatch(r"QC-[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}", out["copy_id"]) and out["issued_by"] == "sho.a"
    [ev] = world.api.events("qr_copy.issued")
    assert ev.details["copy_id"] == out["copy_id"] and ev.actor_id == "sho.a" and ev.reason == "Copy for the court file"
    assert ev.details["original_check"] == "equivalent"
    with world.api.sf() as s:
        c = s.scalar(select(QrCopy))
        assert c.custody_event_id == ev.id and c.payload.startswith("PRM-QR1.") and c.key_version == 1
        so = s.get(StorageObject, c.storage_object_id)
        assert so.object_key == f"copies/{c.copy_id}.pdf" and so.lock_mode == "COMPLIANCE"


def test_the_issued_pdf_has_the_qr_and_the_printed_id(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    assert pdf.startswith(b"%PDF")
    imgs = qr.images_from_upload(pdf, "application/pdf")
    [text] = qr.read_qr_texts(imgs[0])
    p = qr.parse(text)
    assert p is not None and p.copy_id == copy_id and p.version_no == 1
    assert str(p.document_id) == world.doc  # inside the QR, never in a public answer
    assert qr.check_signature(p, world.ks.public_keys(SEAL_KEY_NAME))
    [ev] = world.api.events("qr_copy.downloaded")
    assert ev.details["copy_id"] == copy_id and ev.actor_id == "clerk.a"


@pytest.mark.parametrize("user", [IO, CLERK, AUDITOR, OUTSIDER])
def test_everyone_but_a_supervisor_member_is_refused_to_issue(world: World, user: tuple[str, str]) -> None:
    world.api.account(*user)
    r = issue(world, user)
    assert r.status_code == 403, r.text
    assert world.api.events("qr_copy.issued") == []
    assert any(e.details.get("code") in ("role_not_allowed", "not_a_member") for e in world.api.events("access.denied"))


def test_a_supervisor_of_another_case_is_refused(world: World) -> None:
    other = new_case(world.api, ("io.b", "IO"))
    add(world.api, other, "sho.b", "SUPERVISOR", ("io.b", "IO"))
    assert issue(world, ("sho.b", "SUPERVISOR")).status_code == 403


def test_an_io_asks_and_the_supervisor_issues_or_declines(world: World) -> None:
    api = world.api
    r = api.client.post(f"/documents/{world.doc}/versions/1/qr-copy-requests", headers=api.as_user(*IO),
                        json={"reason": "Court needs a copy on Monday"})
    assert r.status_code == 201 and r.json()["status"] == "open", r.text
    req = r.json()["id"]
    assert api.client.post(f"/documents/{world.doc}/versions/1/qr-copy-requests", headers=api.as_user(*CLERK),
                           json={"reason": "x"}).status_code == 403
    assert api.client.post(f"/qr-copy-requests/{req}/issue", headers=api.as_user(*IO), json={}).status_code == 403
    listed = api.client.get(f"/documents/{world.doc}/qr-copy-requests", headers=api.as_user(*SHO)).json()
    assert [(x["id"], x["status"], x["requested_by"]) for x in listed] == [(req, "open", "io.sharma")]
    ok = api.client.post(f"/qr-copy-requests/{req}/issue", headers=api.as_user(*SHO), json={})
    assert ok.status_code == 201 and ok.json()["request_id"] == req and ok.json()["reason"] == "Court needs a copy on Monday"
    assert api.client.post(f"/qr-copy-requests/{req}/decline", headers=api.as_user(*SHO), json={}).status_code == 409
    done = api.client.get(f"/documents/{world.doc}/qr-copy-requests", headers=api.as_user(*IO)).json()[0]
    assert done["status"] == "issued" and done["copy_id"] == ok.json()["copy_id"]
    # a second request is declined
    req2 = api.client.post(f"/documents/{world.doc}/versions/1/qr-copy-requests", headers=api.as_user(*IO),
                           json={"reason": "Another copy"}).json()["id"]
    d = api.client.post(f"/qr-copy-requests/{req2}/decline", headers=api.as_user(*SHO), json={"note": "Not needed"})
    assert d.status_code == 200 and d.json()["status"] == "declined" and d.json()["note"] == "Not needed"
    assert api.client.post(f"/qr-copy-requests/{req2}/issue", headers=api.as_user(*SHO), json={}).status_code == 409
    assert [e.event_type for e in api.events() if e.event_type.startswith("qr_copy.")] == [
        "qr_copy.requested", "qr_copy.issued", "qr_copy.requested", "qr_copy.declined"]


def test_download_is_for_members_with_a_read_role_only(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    api = world.api
    assert api.client.get(f"/qr-copies/{copy_id}/download", headers=api.as_user(*IO)).content == pdf
    api.account(*OUTSIDER)
    assert api.client.get(f"/qr-copies/{copy_id}/download", headers=api.as_user(*OUTSIDER)).status_code == 403
    assert api.client.get(f"/qr-copies/{copy_id}/download", headers=api.as_user(*AUDITOR)).status_code == 403
    assert api.client.get("/qr-copies/not-an-id/download", headers=api.as_user(*IO)).status_code == 404


def test_a_stored_original_that_fails_its_check_gets_no_copy(world: World) -> None:
    """The copy is built from the sealed stored version only. If its bytes changed, none is made (threat T48)."""
    with world.api.sf() as s:
        so = s.scalars(select(StorageObject).where(StorageObject.object_key.like("%"))).first()
    world.api.store._objects[so.object_key][0].data = b"not the original any more"
    r = issue(world)
    assert r.status_code == 409 and r.json()["error"] == "original_check_failed"
    with world.api.sf() as s:
        assert s.scalar(select(QrCopy)) is None


def test_a_version_without_a_seal_gets_no_copy(make_api) -> None:  # type: ignore[no-untyped-def]
    api = make_api(max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000)  # sealing is off
    case_id = new_case(api, IO)
    add(api, case_id, *SHO)
    doc = upload(api, case_id, ORIGINAL, name="fir.png").json()["document_id"]
    r = api.client.post(f"/documents/{doc}/versions/1/qr-copies", headers=api.as_user(*SHO), json={"reason": "x"})
    assert r.status_code == 503 and r.json()["error"] == "sealing_not_configured"


# ---- the public page: every outcome ---------------------------------------------------------------------------

def test_a_valid_copy_matches_the_sealed_record(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    out = check(world, pdf)
    assert out == {"status": "done", "outcome": "match", "message": "This copy matches the sealed record.",
                   "copy_id": copy_id}
    assert world.api.scratch.keys() == []  # the upload is deleted when the check ends


def test_a_changed_critical_field_gives_the_fixed_message_and_staff_see_the_field(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    out = check(world, pdf, LinesEngine({"0142/2026": "0143/2026"}))
    assert out["outcome"] == "critical_change" and out["message"] == "A critical field was changed."
    assert out["copy_id"] == copy_id
    api = world.api
    with api.sf() as s:
        res = s.scalar(select(PublicCheckResult))
        vid = str(res.candidate_id)
    for user in (CLERK, IO, SHO):  # a Court Clerk member too
        v = api.client.get(f"/verifications/{vid}", headers=api.as_user(*user)).json()
        assert v["status"] == "done" and v["created_by"] == "public"
        assert (v["verdict"]["verdict"], v["verdict"]["severity"]) == ("Tampered", "Major")
        [ch] = v["verdict"]["record"]["changes"]
        assert ch["key"] == "fir_number"
    values = api.client.get(f"/verifications/{vid}/values", headers=api.as_user(*CLERK)).json()
    assert values["available"] is True
    listed = api.client.get(f"/documents/{world.doc}/qr-copies", headers=api.as_user(*CLERK)).json()
    [c] = listed
    assert c["copy_id"] == copy_id and [(p["outcome"], p["verdict"], p["severity"]) for p in c["public_checks"]] == [
        ("critical_change", "Tampered", "Major")]
    assert api.client.get(f"/verifications/{vid}", headers=api.as_user(*OUTSIDER)).status_code in (403, 404)
    assert api.client.get(f"/documents/{world.doc}/verifications", headers=api.as_user(*CLERK)).json()[0][
        "verification_id"] == vid
    assert api.scratch.keys() == []


def test_a_qr_copied_onto_other_content_gives_the_critical_change_message(world: World) -> None:
    """The QR is valid, but the page under it says something else: the content is compared, not only the QR."""
    copy_id, pdf = issued_pdf(world)
    other = LinesEngine({"Chandoli": "Rampur", "0142/2026": "0777/2026", "Rs 45,000/-": "Rs 99,000/-"})
    out = check(world, pdf, other)
    assert out["outcome"] == "critical_change" and out["message"] == "A critical field was changed."


def test_a_minor_change_has_its_own_fixed_message(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.verify import public_task

    copy_id, pdf = issued_pdf(world)
    monkeypatch.setattr(public_task, "outcome_for", lambda v, s: "minor_change")  # the mapping is tested below
    assert check(world, pdf)["message"] == "A minor change was found compared with the sealed record."


def test_the_verdicts_map_to_the_closed_outcomes() -> None:
    from app.verify.public import outcome_for

    assert [outcome_for(v, s) for v, s in [("Identical", "None"), ("Equivalent", "None"), ("Tampered", "Major"),
                                          ("Tampered", "Minor"), ("Inconclusive", "None"), ("Not supported", "None")]] == [
        "match", "match", "critical_change", "minor_change", "unreadable", "unreadable"]
    assert set(MESSAGES) == {"match", "critical_change", "minor_change", "unreadable", "qr_invalid", "no_qr", "unavailable"}


def test_an_unreadable_copy_asks_for_a_clearer_photo(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    out = check(world, pdf, LinesEngine({"0142/2026": "0148/2026"}, conf={"0148/2026": 0.4}))
    assert out["outcome"] == "unreadable"
    assert out["message"] == "We could not check this copy. Please take a clearer photo of the whole page."


def test_a_page_without_a_qr_says_so(world: World) -> None:
    out = check(world, ORIGINAL, name="photo.png", media="image/png")
    assert out["outcome"] == "no_qr" and out["message"] == "No QR code was found on this page." and out["copy_id"] is None
    assert world.api.scratch.keys() == []


def test_another_kind_of_qr_is_no_pramaan_qr(world: World) -> None:
    other = qr.stamp_pdf(ORIGINAL, "image/png", "HTTP://EXAMPLE.COM/PAY", "QC-ABCD-EFGH", "2026-11-27")
    assert check(world, other)["outcome"] == "no_qr"


def test_a_forged_qr_is_not_valid(world: World) -> None:
    """Right shape, right fields, signed by a key that is not the server's."""
    copy_id, _ = issued_pdf(world)
    with world.api.sf() as s:
        c = s.scalar(select(QrCopy))
        version_id = c.document_version_id
    forger = LocalKeyService()
    p, _ = qr.sign(forger, SEAL_KEY_NAME, copy_id, uuid.UUID(world.doc), 1, c.record_sha256)
    out = check(world, pdf_with_payload(p.text(), copy_id))
    assert out["outcome"] == "qr_invalid" and out["message"] == "This QR code is not valid." and out["copy_id"] is None
    assert version_id is not None


def test_an_edited_payload_is_not_valid(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    [text] = qr.read_qr_texts(qr.images_from_upload(pdf, "application/pdf")[0])
    p = qr.parse(text)
    assert p is not None
    edits = {"version": text.replace(f".{p.version_no}.", ".2.", 1),
             "document": ".".join([qr.MAGIC, p.copy_id, qr.b32(uuid.uuid4().bytes), str(p.version_no), p.hash_b32,
                                   str(p.key_version), p.signature_b32]),
             "hash": ".".join([qr.MAGIC, p.copy_id, p.doc_b32, str(p.version_no), qr.short_hash("cd" * 32),
                               str(p.key_version), p.signature_b32]),
             "copy id": text.replace(p.copy_id, "QC-AAAA-AAAA", 1)}
    for name, edited in edits.items():
        assert qr.parse(edited) is not None and edited != text, name
        assert check(world, pdf_with_payload(edited, p.copy_id))["outcome"] == "qr_invalid", name


def test_a_signature_from_a_known_key_over_the_wrong_message_is_not_valid(world: World) -> None:
    """A QR signature can not be taken from, or made out of, a seal signature (domain separation)."""
    copy_id, _ = issued_pdf(world)
    with world.api.sf() as s:
        seal_sig = s.scalar(select(QrCopy)).signature  # the QR's own signature is fine; use a seal's instead
        from app.seal.models import Seal
        seal = s.scalar(select(Seal))
    import base64
    forged = qr.build_payload(copy_id, uuid.UUID(world.doc), 1, seal.record_sha256, seal.key_version,
                              base64.b64decode(seal.signature))
    assert seal_sig != seal.signature
    assert check(world, pdf_with_payload(forged.text(), copy_id))["outcome"] == "qr_invalid"


def test_an_unknown_key_version_is_not_valid(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    [text] = qr.read_qr_texts(qr.images_from_upload(pdf, "application/pdf")[0])
    p = qr.parse(text)
    assert p is not None
    bad = ".".join([qr.MAGIC, p.copy_id, p.doc_b32, str(p.version_no), p.hash_b32, "7", p.signature_b32])
    assert check(world, pdf_with_payload(bad, copy_id))["outcome"] == "qr_invalid"


def test_a_valid_signature_for_a_copy_this_server_did_not_issue_is_not_valid(world: World) -> None:
    """Signed by the real key but never issued (for example a signature made for a test and kept): no such copy row."""
    with world.api.sf() as s:
        from app.seal.models import Seal
        seal = s.scalar(select(Seal))
    p, _ = qr.sign(world.ks, SEAL_KEY_NAME, "QC-ZZZZ-ZZZZ", uuid.UUID(world.doc), 1, seal.record_sha256)
    assert qr.check_signature(p, world.ks.public_keys(SEAL_KEY_NAME))
    assert check(world, pdf_with_payload(p.text(), "QC-ZZZZ-ZZZZ"))["outcome"] == "qr_invalid"


# ---- the public page: what it never says ----------------------------------------------------------------------

def _walk(w: World, engines: dict[str, Any]) -> list[tuple[str, str, dict[str, str]]]:
    """Every public route with every outcome; returns (what, body text, headers)."""
    seen: list[tuple[str, str, dict[str, str]]] = []
    copy_id, pdf = issued_pdf(w)
    [text] = qr.read_qr_texts(qr.images_from_upload(pdf, "application/pdf")[0])
    p = qr.parse(text)
    forged = pdf_with_payload(qr.sign(LocalKeyService(), SEAL_KEY_NAME, copy_id, uuid.UUID(w.doc), 1, "ab" * 32)[0].text(),
                              copy_id)
    cases = [("match", pdf, None), ("critical", pdf, LinesEngine({"0142/2026": "0143/2026"})),
             ("unreadable", pdf, LinesEngine({"0142/2026": "0148/2026"}, conf={"0148/2026": 0.4})),
             ("no qr", ORIGINAL, None), ("invalid", forged, None)]
    for what, data, engine in cases:
        media = "image/png" if data is ORIGINAL else "application/pdf"
        r = send_public(w, data, name="x.png" if media == "image/png" else "x.pdf", media=media)
        seen.append((f"{what} POST", r.text, dict(r.headers)))
        work_public(w, engine)
        s = w.api.client.get(f"/public/checks/{r.json()['token']}")
        seen.append((f"{what} GET", s.text, dict(s.headers)))
    r = send_public(w, b"just some text", name="note.txt", media="text/plain")
    seen.append(("text file POST", r.text, dict(r.headers)))
    assert r.status_code == 422 and r.json()["error"] == "file_not_accepted"
    r = w.api.client.get("/public/checks/" + "z" * 43)
    seen.append(("unknown token GET", r.text, dict(r.headers)))
    assert r.status_code == 404
    r = w.api.client.post("/public/checks")
    seen.append(("no file POST", r.text, dict(r.headers)))
    assert p is not None
    return seen


def test_no_public_answer_names_a_field_a_value_a_place_or_the_document(world: World) -> None:
    """Walks every public route and every outcome. The staff view of the same checks does name the field."""
    seen = _walk(world, {})
    with world.api.sf() as s:
        from app.cases.models import Case
        from app.evidence.models import Document
        case_number = s.scalar(select(Case.case_number))
        title = s.scalar(select(Document.title))
        version_id = str(s.scalar(select(StorageObject.id)))
    banned = [world.doc, world.case_id, case_number, title, version_id, *FIELDS_AND_VALUES, "fir.png", "page_no", "page_count",
              "box", "score", "confidence", "Tampered", "Major", "Equivalent", "request_id_of_doc"]
    allowed_copy = re.compile(r"QC-[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}")
    assert len(seen) == 13
    for what, body, headers in seen:
        blob = (body + " " + " ".join(f"{k}: {v}" for k, v in headers.items())).lower()
        for b in banned:
            assert b.lower() not in blob, (what, b)
        assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", blob), what  # no UUID
        for m in allowed_copy.findall(body):
            assert m  # the printed copy ID may be echoed
    # every message a visitor can get is on the closed list
    texts = {m for _, body, _ in seen for m in re.findall(r'"message":"([^"]+)"', body)}
    assert texts <= set(MESSAGES.values()) | {v[1] for v in REFUSALS.values()}


def test_the_public_error_for_a_bad_file_is_fixed_text(world: World) -> None:
    r = send_public(world, b"\x00\x01 not a pdf", name="Secret case 77.pdf")
    body = r.json()
    assert r.status_code == 422 and body["message"] == REFUSALS["file_not_accepted"][1]
    assert "Secret case" not in r.text and ".pdf" not in r.text  # the random request ID can hold any digits


def test_a_virus_is_refused_with_no_signature_name(make_api) -> None:  # type: ignore[no-untyped-def]
    class Infected:
        def scan(self, fp: Any) -> str:
            return "Test.Signature.Name"

    api = make_api(key_service=LocalKeyService(), seal_at_intake=True, auth_secret_key="test-only-auth-key-" + "x" * 32,
                   scanner=Infected(), max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000)
    r = api.client.post("/public/checks", files=[("files", ("a.pdf", pdf_with_payload("PRM-QR1.X"), "application/pdf"))])
    assert r.status_code == 422 and "Test.Signature" not in r.text and r.json()["error"] == "file_not_accepted"
    assert [e.details["signature"] for e in api.events("upload.quarantined")] == ["Test.Signature.Name"]  # staff can see it


def test_the_scanner_being_down_fails_closed_with_a_fixed_message(make_api) -> None:  # type: ignore[no-untyped-def]
    from app.evidence.scan import ScannerUnavailable

    class Down:
        def scan(self, fp: Any) -> str:
            raise ScannerUnavailable("down")

    api = make_api(key_service=LocalKeyService(), seal_at_intake=True, auth_secret_key="test-only-auth-key-" + "x" * 32,
                   scanner=Down(), clamav_required=True, max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000)
    r = api.client.post("/public/checks", files=[("files", ("a.pdf", pdf_with_payload("PRM-QR1.X"), "application/pdf"))])
    assert r.status_code == 503 and r.json()["message"] == MESSAGES["unavailable"]


def test_the_file_is_not_stored_as_evidence_and_is_gone_after_the_check(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    with world.api.sf() as s:
        before = len(list(s.scalars(select(StorageObject))))
    r = send_public(world, pdf)
    assert len(world.api.scratch.keys()) == 2  # the file and its list, while the check waits
    work_public(world, LinesEngine({"0142/2026": "0143/2026"}))
    with world.api.sf() as s:
        assert len(list(s.scalars(select(StorageObject)))) == before  # nothing new in evidence storage
    assert world.api.scratch.keys() == []
    assert not any(k.startswith(("candidates/", "public")) for k in world.api.store._objects)
    assert r.status_code == 202


def test_a_staff_rerun_of_a_public_check_says_the_photo_is_gone(world: World) -> None:
    from app.verify.task import run_verify

    copy_id, pdf = issued_pdf(world)
    check(world, pdf, LinesEngine({"0142/2026": "0143/2026"}))
    with world.api.sf() as s:
        vid = str(s.scalar(select(PublicCheckResult)).candidate_id)
    r = world.api.client.post(f"/verifications/{vid}/rerun", headers=world.api.as_user(*CLERK))
    assert r.status_code == 202, r.text
    job = world.api.verify_queued.pop(0)
    assert run_verify(job, world.api.sf, world.api.store, FIELD_KEY, "abc", get_engine=lambda n: FirEngine(),
                      get_orientation=None) == "failed"
    out = world.api.client.get(f"/verifications/{vid}", headers=world.api.as_user(*CLERK)).json()
    assert "not kept" in " ".join(out["errors"])
    assert world.api.client.get(f"/verifications/{vid}/pages/1", headers=world.api.as_user(*CLERK)).status_code == 404


# ---- every public check is a custody event; limits ------------------------------------------------------------

def test_every_public_check_is_a_custody_event_with_a_keyed_address_hash(world: World) -> None:
    copy_id, pdf = issued_pdf(world)
    check(world, pdf, LinesEngine({"0142/2026": "0143/2026"}))
    check(world, ORIGINAL, name="p.png", media="image/png")
    send_public(world, b"not a file")  # refused: also an event
    events = world.api.events("public.verified")
    assert [e.details["outcome"] for e in events] == ["critical_change", "no_qr", "not_accepted"]
    assert events[0].details["copy_id"] == copy_id and events[0].document_id is not None
    assert events[1].document_id is None and events[1].case_id is None
    secret = "test-only-auth-key-" + "x" * 32
    from app.verify.public import ip_tag

    for e in events:
        assert e.actor_id == "public" and e.actor_role == "PUBLIC" and e.client_ip is None
        assert e.details["ip_tag"] == ip_tag("testclient", secret) and re.fullmatch(r"[0-9a-f]{16}", e.details["ip_tag"])
        assert "testclient" not in str(e.details) and "x.pdf" not in str(e.details) and "p.png" not in str(e.details)
    assert ip_tag("1.2.3.4", secret) != ip_tag("1.2.3.4", secret + "y")  # keyed
    # the event of the first check sits in the document's timeline for staff
    tl = world.api.client.get(f"/documents/{world.doc}/custody", headers=world.api.as_user(*CLERK)).json()
    assert "public.verified" in [e["event_type"] for e in tl["events"]]


def test_the_app_limits_checks_per_address_and_waiting_checks(make_api) -> None:  # type: ignore[no-untyped-def]
    api = make_api(key_service=LocalKeyService(), seal_at_intake=True, auth_secret_key="test-only-auth-key-" + "x" * 32,
                   public_checks_per_minute=2, public_pending_max=3, max_upload_bytes=4 * 1024 * 1024,
                   max_image_pixels=4_000_000)
    f = [("files", ("a.pdf", pdf_with_payload("PRM-QR1.X"), "application/pdf"))]
    assert [api.client.post("/public/checks", files=f).status_code for _ in range(3)] == [202, 202, 429]
    r = api.client.post("/public/checks", files=f)
    assert r.json()["message"] == REFUSALS["rate_limited"][1]
    api2 = make_api(key_service=LocalKeyService(), seal_at_intake=True, auth_secret_key="test-only-auth-key-" + "x" * 32,
                    public_checks_per_minute=100, public_pending_max=2, max_upload_bytes=4 * 1024 * 1024,
                    max_image_pixels=4_000_000)
    assert [api2.client.post("/public/checks", files=f).status_code for _ in range(3)] == [202, 202, 429]
    assert api2.client.post("/public/checks", files=f).json()["error"] == "busy"


def test_the_upload_is_capped(world: World) -> None:
    big = b"%PDF-1.4\n" + b"0" * (3 * 1024 * 1024)
    r = send_public(world, big)
    assert r.status_code in (413, 422) and "message" in r.json()


def test_nginx_limits_the_public_routes_on_the_normalised_path() -> None:
    conf = (ROOT / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    assert "limit_req_zone $public_key zone=pramaan_public:" in conf
    assert "limit_req_zone $public_poll_key zone=pramaan_public_poll:" in conf
    post = re.search(r'map "\$request_method:\$api_path" \$public_key \{(.*?)[\n]\}', conf, re.S)
    poll = re.search(r'map "\$request_method:\$api_path" \$public_poll_key \{(.*?)[\n]\}', conf, re.S)
    assert post is not None and '"~^POST:/api/public/checks/?$" $binary_remote_addr' in post.group(1)
    assert poll is not None and '"~^GET:/api/public/checks/[^/]+/?$" $binary_remote_addr' in poll.group(1)
    loc = conf[conf.rindex("location /api/ {"):].split("location / {")[0]
    assert "limit_req zone=pramaan_public burst=" in loc and "limit_req zone=pramaan_public_poll burst=" in loc
    assert "set $api_path $uri;" in conf  # the same normalised path the M4 fix uses


def test_a_token_is_unguessable_and_stored_hashed(world: World) -> None:
    r = send_public(world, ORIGINAL, name="p.png", media="image/png")
    token = r.json()["token"]
    assert len(token) >= 43 and token not in io.StringIO(r.text).read().replace(token, "", 1)
    with world.api.sf() as s:
        row = s.scalar(select(PublicCheck))
        assert row.token_hash == hashlib.sha256(token.encode()).hexdigest() and token not in str(row.__dict__)
    assert world.api.client.get(f"/public/checks/{token}").json() == {"status": "working"}
    assert world.api.client.get(f"/public/checks/{token[:-1]}x").status_code == 404
