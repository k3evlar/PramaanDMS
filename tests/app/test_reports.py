"""Phase 26: signed forensic reports and Section 63 drafts.

The original is a synthetic page read by a fixed fake engine (as in test_verify_api); the PDF, the signature and the
storage are the real code. The PDF text is read back with pypdfium2, so what is checked is what a person sees.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from app.crypto.keys import SEAL_KEY_NAME, LocalKeyService
from app.custody.models import EVENT_TYPES
from app.evidence.models import StorageObject
from app.investigate.models import IntegrityCheckpoint
from app.reports import sign
from app.reports.models import Report
from app.legalhash.models import DONE

from .conftest import Api
from .test_intake_api import add, new_case, upload
from .test_ocr_jobs import FIELD_KEY, run_with_key
from .test_verify_api import ORIGINAL, LinesEngine, copy_png, result, send, work

IO = ("io.sharma", "IO")
SHO = ("sho.a", "SUPERVISOR")
CLERK = ("clerk.a", "CLERK")
AUDITOR = ("aud.a", "AUDITOR")
ADMIN = ("adm.a", "ADMIN")
OUTSIDER = ("io.other", "IO")
ROOT = Path(__file__).resolve().parents[2]
BANNED = ("tamper-proof", "unhackable", "100% secure", "court admissible", "legally valid", "certified", "compliant with")
WATERMARK = "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE."


@pytest.fixture(autouse=True)
def _insert_only_tables_are_never_updated():  # type: ignore[no-untyped-def]
    """PostgreSQL takes UPDATE away from the app role on `reports` (migration 0018), but SQLite does not: this fails any
    test in this file in which a report row is changed after it was added."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    def check(session, *_):  # type: ignore[no-untyped-def]
        changed = [o for o in session.dirty if isinstance(o, Report) and session.is_modified(o)]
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


def build(make_api: Any, **settings: Any) -> World:
    ks = LocalKeyService()
    api = make_api(key_service=ks, seal_at_intake=True, auth_secret_key="test-only-auth-key-" + "x" * 32,
                   max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000, **settings)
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


@pytest.fixture
def world(make_api) -> World:  # type: ignore[no-untyped-def]
    return build(make_api)


def check_copy(w: World, engine: Any = None, seed: int = 1) -> str:
    r = send(w.api, w.doc, [copy_png(seed)])
    assert r.status_code == 202, r.text
    assert work(w.api, engine) == DONE
    return r.json()["verification_id"]


def tampered(w: World) -> str:
    return check_copy(w, LinesEngine({"0142/2026": "0143/2026"}))


def make(w: World, vid: str, user: tuple[str, str] = IO) -> Any:
    return w.api.client.post(f"/verifications/{vid}/report", headers=w.api.as_user(*user))


def s63(w: World, user: tuple[str, str] = IO, version: int = 1) -> Any:
    return w.api.client.post(f"/documents/{w.doc}/versions/{version}/section-63-draft", headers=w.api.as_user(*user))


def download(w: World, rid: str, user: tuple[str, str] = IO) -> bytes:
    r = w.api.client.get(f"/reports/{rid}/download", headers=w.api.as_user(*user))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    return r.content


def pages_text(pdf: bytes) -> list[str]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf)
    try:
        return [" ".join(doc[i].get_textpage().get_text_range().split()) for i in range(len(doc))]
    finally:
        doc.close()


def public_keys(w: World) -> dict[int, bytes]:
    return w.ks.public_keys(SEAL_KEY_NAME)


# ---- the forensic report ----------------------------------------------------------------------------------------

def test_a_tampered_report_holds_the_verdict_changes_hashes_and_versions(world: World) -> None:
    vid = tampered(world)
    r = make(world, vid)
    assert r.status_code == 201, r.text
    rep = r.json()
    pdf = download(world, rep["report_id"])
    text = " ".join(pages_text(pdf))
    ver = result(world.api, vid)
    rec = ver["verdict"]["record"]
    assert "Forensic verification report" in text and "Restricted: contains case content" in text
    assert "Tampered (Major)" in text and "At least one difference was read clearly" in text
    assert "FIR number" in text and "0142/2026" in text and "0143/2026" in text  # field, old value, new value
    assert rec["original"]["sha256"] in text and ver["candidate_sha256"] in text
    assert "Pramaan DMS 0.3.0, build unknown" in text  # the test settings carry no build commit
    assert "with simulated captures (scan and phone photo made by software). No real scans or real phone photos were measured." in text
    assert "This report supports officer review. It is not a legal finding." in text
    assert " IST (" in text and " UTC on " in text
    assert "min_conf" in text and "verify_rules" in text  # thresholds and versions from the stored record
    assert "Made by io.sharma" in text
    assert "0.873 (288 of 330)" in text  # the error rates file (Phase 27 test run)
    lowered = text.lower()
    assert not [b for b in BANNED if b in lowered]


def test_every_page_has_the_report_id_and_a_page_number(world: World) -> None:
    rep = make(world, tampered(world)).json()
    pages = pages_text(download(world, rep["report_id"]))
    for i, t in enumerate(pages, start=1):
        assert rep["report_id"] in t and f"Page {i} of {len(pages)}" in t and "Restricted: contains case content" in t


def test_the_report_content_matches_the_database(world: World) -> None:
    vid = tampered(world)
    rep = make(world, vid).json()
    text = " ".join(pages_text(download(world, rep["report_id"])))
    api = world.api
    with api.sf() as s:
        row = s.scalar(select(Report).where(Report.report_id == rep["report_id"]))
        so = s.get(StorageObject, row.storage_object_id)
        assert row.kind == "forensic" and str(row.verification_id) == vid and row.manifest["verification_id"] == vid
        assert row.pdf_sha256 == hashlib.sha256(api.store.read(so.object_key, so.version_id)).hexdigest()
        assert so.object_key == f"reports/{rep['report_id']}.pdf" and so.lock_mode == "COMPLIANCE"
    events = api.events()
    for e in events:  # the custody history lists what the log held when the report was made
        if e.document_id and e.event_type != "report.generated" and e.id < api.events("report.generated")[0].id:
            assert f"{e.actor_id} ({e.actor_role})" in text
    assert "Document uploaded" in text and "Intake record signed (seal)" in text


def test_a_report_is_a_custody_event_and_an_export_checkpoint(world: World) -> None:
    rep = make(world, tampered(world)).json()
    [ev] = world.api.events("report.generated")
    assert ev.details["report_id"] == rep["report_id"] and ev.details["original_check"] == "equivalent"
    assert ev.actor_id == IO[0] and "0143" not in json.dumps(ev.details)  # no content in the event
    with world.api.sf() as s:
        [cp] = list(s.scalars(select(IntegrityCheckpoint).where(IntegrityCheckpoint.kind == "export")))
        assert cp.result == "equivalent" and cp.custody_event_id == ev.id and cp.document_version_id is not None
    download(world, rep["report_id"], CLERK)
    [dl] = world.api.events("report.downloaded")
    assert dl.details["report_id"] == rep["report_id"] and dl.actor_id == CLERK[0]


def test_an_equivalent_report_is_made_too(world: World) -> None:
    rep = make(world, check_copy(world)).json()
    text = " ".join(pages_text(download(world, rep["report_id"])))
    assert "Equivalent" in text and "No change was found." in text and "Nothing was left unchecked." in text


def test_one_report_per_verification(world: World) -> None:
    vid = tampered(world)
    a = make(world, vid)
    b = make(world, vid, SHO)
    assert a.status_code == 201 and b.status_code == 200 and a.json()["report_id"] == b.json()["report_id"]
    assert len(world.api.events("report.generated")) == 1


def test_a_verification_without_a_result_has_no_report(world: World) -> None:
    r = send(world.api, world.doc, [copy_png(2)])
    assert r.status_code == 202
    out = make(world, r.json()["verification_id"])
    assert out.status_code == 409 and out.json()["error"] == "not_finished"


# ---- signing and the three ways to check ------------------------------------------------------------------------

def test_the_signature_verifies_on_the_server_and_offline(world: World, tmp_path: Path) -> None:
    rep = make(world, tampered(world)).json()
    rid = rep["report_id"]
    v = world.api.client.get(f"/reports/{rid}/verify", headers=world.api.as_user(*CLERK)).json()
    assert v["ok"] is True and v["pdf_hash_ok"] and v["signature_ok"] and v["reasons"] == []
    pdf = download(world, rid)
    detail = world.api.client.get(f"/reports/{rid}", headers=world.api.as_user(*IO)).json()
    m = detail["manifest"]
    assert m["pdf_sha256"] == hashlib.sha256(pdf).hexdigest() and m["key_name"] == SEAL_KEY_NAME and m["kind"] == "forensic"
    assert set(m) == set(sign.MANIFEST_KEYS) and detail["algorithm"] == "Ed25519"
    assert sign.check_report(m, pdf, detail["signature"], public_keys(world)).ok
    # the offline tool, with the JSON that GET /seal/public-keys gives
    from tools.verify_report import run

    keys_doc = {"seal_key": {"versions": [{"version": ver, "public_key_base64": base64.b64encode(k).decode()}
                                          for ver, k in public_keys(world).items()]}}
    (tmp_path / "r.pdf").write_bytes(pdf)
    (tmp_path / "r.json").write_text(json.dumps(detail))
    (tmp_path / "k.json").write_text(json.dumps(keys_doc))
    args = ["--pdf", str(tmp_path / "r.pdf"), "--report", str(tmp_path / "r.json"), "--public-keys", str(tmp_path / "k.json")]
    assert run(args) == 0


def test_one_changed_byte_in_the_pdf_fails(world: World, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rep = make(world, tampered(world)).json()
    pdf = download(world, rep["report_id"])
    detail = world.api.client.get(f"/reports/{rep['report_id']}", headers=world.api.as_user(*IO)).json()
    bad = bytearray(pdf)
    bad[len(bad) // 2] ^= 0x01
    res = sign.check_report(detail["manifest"], bytes(bad), detail["signature"], public_keys(world))
    assert not res.ok and not res.pdf_hash_ok and res.signature_ok
    from tools.verify_report import run

    keys_doc = {"seal_key": {"versions": [{"version": ver, "public_key_base64": base64.b64encode(k).decode()}
                                          for ver, k in public_keys(world).items()]}}
    (tmp_path / "r.pdf").write_bytes(bytes(bad))
    (tmp_path / "r.json").write_text(json.dumps(detail))
    (tmp_path / "k.json").write_text(json.dumps(keys_doc))
    capsys.readouterr()
    assert run(["--pdf", str(tmp_path / "r.pdf"), "--report", str(tmp_path / "r.json"),
                "--public-keys", str(tmp_path / "k.json")]) == 1
    assert "FAILED" in capsys.readouterr().out


@pytest.mark.parametrize("field,value", [("generated_by", "someone.else"), ("pdf_sha256", "0" * 64), ("version_no", 2),
                                         ("report_id", "RP-AAAA-AAAA"), ("generated_at", "2020-01-01T00:00:00+00:00"),
                                         ("code_commit", "evil"), ("key_version", 2), ("kind", "section63"),
                                         ("document_id", "00000000-0000-4000-8000-000000000000")])
def test_one_changed_field_of_the_manifest_fails(world: World, field: str, value: Any) -> None:
    rep = make(world, tampered(world)).json()
    pdf = download(world, rep["report_id"])
    detail = world.api.client.get(f"/reports/{rep['report_id']}", headers=world.api.as_user(*IO)).json()
    bad = {**detail["manifest"], field: value}
    keys = {**public_keys(world), 2: public_keys(world)[1]}  # so a changed key version is not just "unknown key"
    res = sign.check_report(bad, pdf, detail["signature"], keys)
    assert not res.ok


def test_a_changed_signature_or_an_unknown_key_fails(world: World) -> None:
    rep = make(world, tampered(world)).json()
    pdf = download(world, rep["report_id"])
    d = world.api.client.get(f"/reports/{rep['report_id']}", headers=world.api.as_user(*IO)).json()
    raw = bytearray(base64.b64decode(d["signature"]))
    raw[0] ^= 1
    assert not sign.check_report(d["manifest"], pdf, base64.b64encode(bytes(raw)).decode(), public_keys(world)).ok
    assert not sign.check_report(d["manifest"], pdf, d["signature"], {}).ok
    assert not sign.check_report({"x": 1}, pdf, d["signature"], public_keys(world)).ok


def test_the_signed_text_is_domain_separated() -> None:
    m = sign.build_manifest(report_id="RP-AAAA-BBBB", kind="forensic", document_id="d", version_no=1, verification_id=None,
                            pdf_sha256="0" * 64, generated_at="t", generated_by="u", key_name=SEAL_KEY_NAME,
                            key_version=1, code_commit="c")
    msg = sign.signed_message(m)
    assert msg.startswith(b"pramaan-report-v1\n") and not msg.startswith(b"{")
    ks = LocalKeyService()
    from app.seal.record import canonical

    sig, _ = ks.sign(SEAL_KEY_NAME, canonical(m))  # a seal-style signature over the bare manifest is not a report signature
    assert not sign.check_report(m, b"", sig, ks.public_keys(SEAL_KEY_NAME)).signature_ok


def test_the_server_check_fails_when_the_stored_pdf_changes(world: World) -> None:
    rep = make(world, tampered(world)).json()
    with world.api.sf() as s:
        so = s.get(StorageObject, s.scalar(select(Report.storage_object_id)))
        key = so.object_key
    world.api.store._objects[key][0].data = b"%PDF-1.4 not the report any more"
    v = world.api.client.get(f"/reports/{rep['report_id']}/verify", headers=world.api.as_user(*IO)).json()
    assert v["ok"] is False and v["pdf_hash_ok"] is False
    d = world.api.client.get(f"/reports/{rep['report_id']}/download", headers=world.api.as_user(*IO))
    assert d.status_code == 409 and d.json()["error"] == "report_changed"


# ---- the live check, limit, roles --------------------------------------------------------------------------------

def test_a_failed_live_check_makes_no_report(world: World) -> None:
    vid = tampered(world)
    with world.api.sf() as s:
        so = s.scalars(select(StorageObject).where(StorageObject.object_key.like("%fir%") | StorageObject.object_key.like("originals/%"))).first()
        key = s.get(StorageObject, so.id).object_key
    world.api.store._objects[key][0].data = b"not the original any more"
    r = make(world, vid)
    assert r.status_code == 409 and r.json()["error"] == "original_check_failed"
    assert s63(world).status_code == 409
    with world.api.sf() as s:
        assert s.scalar(select(Report.id)) is None
        assert any(c.result == "tampered" and c.kind == "export" for c in s.scalars(select(IntegrityCheckpoint)))
    refusals = world.api.events("report.refused")
    assert len(refusals) == 2 and refusals[0].details["original_check"] == "tampered"
    assert world.api.events("report.generated") == []


def test_the_hourly_limit_refuses_with_429_and_a_fixed_message(make_api) -> None:  # type: ignore[no-untyped-def]
    w = build(make_api, reports_per_hour=2)
    assert make(w, check_copy(w, seed=1)).status_code == 201
    assert make(w, check_copy(w, seed=2)).status_code == 201
    r = make(w, check_copy(w, seed=3))
    assert r.status_code == 429 and r.json()["error"] == "rate_limited"
    assert r.json()["message"] == "You have made too many reports in the last hour. Try again later."
    assert s63(w).status_code == 429  # one limit for both kinds
    assert make(w, check_copy(w, seed=4), SHO).status_code == 201  # another person has their own count
    [e, *_] = w.api.events("report.refused")
    assert e.details["code"] == "rate_limited"


def test_asking_for_a_report_that_exists_does_not_count_against_the_limit(make_api) -> None:  # type: ignore[no-untyped-def]
    w = build(make_api, reports_per_hour=1)
    vid = check_copy(w)
    for _ in range(3):
        assert make(w, vid).status_code in (200, 201)


@pytest.mark.parametrize("user,allowed", [(IO, True), (SHO, True), (CLERK, True), (AUDITOR, False), (ADMIN, False), (OUTSIDER, False)])
def test_who_may_make_a_forensic_report(world: World, user: tuple[str, str], allowed: bool) -> None:
    world.api.account(*user)
    vid = check_copy(world)
    r = make(world, vid, user)
    assert (r.status_code == 201) is allowed, r.text
    if not allowed:
        assert r.status_code == 403 and world.api.events("report.generated") == []
        assert world.api.events("access.denied")[-1].actor_id == user[0]


@pytest.mark.parametrize("user,allowed", [(IO, True), (SHO, True), (CLERK, False), (AUDITOR, False), (ADMIN, False), (OUTSIDER, False)])
def test_who_may_make_a_section_63_draft(world: World, user: tuple[str, str], allowed: bool) -> None:
    world.api.account(*user)
    r = s63(world, user)
    assert (r.status_code == 201) is allowed, r.text
    if not allowed:
        assert r.status_code == 403 and world.api.events("report.generated") == []
        assert world.api.events("access.denied")[-1].actor_id == user[0]


def test_a_clerk_cannot_read_a_section_63_draft_but_reads_forensic_reports(world: World) -> None:
    draft = s63(world).json()["report_id"]
    fr = make(world, check_copy(world)).json()["report_id"]
    for path in ("", "/download", "/verify"):
        assert world.api.client.get(f"/reports/{draft}{path}", headers=world.api.as_user(*CLERK)).status_code == 403
        assert world.api.client.get(f"/reports/{fr}{path}", headers=world.api.as_user(*CLERK)).status_code == 200
    ids = [x["report_id"] for x in world.api.client.get(f"/documents/{world.doc}/reports", headers=world.api.as_user(*CLERK)).json()]
    assert ids == [fr]
    mine = [x["report_id"] for x in world.api.client.get("/reports", headers=world.api.as_user(*CLERK)).json()]
    assert mine == [fr]
    both = {x["report_id"] for x in world.api.client.get("/reports", headers=world.api.as_user(*IO)).json()}
    assert both == {draft, fr}
    assert world.api.client.get("/reports", headers=world.api.as_user(*AUDITOR)).status_code == 403


def test_a_member_of_another_case_cannot_reach_a_report(world: World) -> None:
    rid = make(world, check_copy(world)).json()["report_id"]
    other = new_case(world.api, OUTSIDER)
    assert other
    for path in ("", "/download", "/verify"):
        r = world.api.client.get(f"/reports/{rid}{path}", headers=world.api.as_user(*OUTSIDER))
        assert r.status_code == 403 and r.json()["error"] == "not_a_member"
    assert world.api.client.get("/reports", headers=world.api.as_user(*OUTSIDER)).json() == []
    assert world.api.client.get("/reports/RP-AAAA-AAAA", headers=world.api.as_user(*IO)).status_code == 404
    assert world.api.client.get("/reports/not-an-id", headers=world.api.as_user(*IO)).status_code == 404


def test_sealing_must_be_on(make_api) -> None:  # type: ignore[no-untyped-def]
    api = make_api(max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000)
    case_id = new_case(api, IO)
    doc = upload(api, case_id, ORIGINAL, name="fir.png").json()["document_id"]
    r = api.client.post(f"/documents/{doc}/versions/1/section-63-draft", headers=api.as_user(*IO))
    assert r.status_code == 503 and r.json()["error"] == "sealing_not_configured"


# ---- the Section 63 draft ---------------------------------------------------------------------------------------

def test_the_draft_carries_the_watermark_on_every_page(world: World) -> None:
    rep = s63(world).json()
    pages = pages_text(download(world, rep["report_id"]))
    assert len(pages) >= 2
    for t in pages:
        assert WATERMARK in t
        assert rep["report_id"] in t


def test_the_draft_holds_only_facts_the_system_has_and_blank_lines(world: World) -> None:
    rep = s63(world).json()
    text = " ".join(pages_text(download(world, rep["report_id"])))
    with world.api.sf() as s:
        from app.evidence.models import DocumentVersion

        v = s.scalar(select(DocumentVersion))
        sha, name, size, uploader = v.sha256, v.original_name, v.size_bytes, v.uploaded_by
    assert sha in text and name in text and str(size) in text and uploader in text
    assert "Hash report" in text and "HASH value" in text and "SHA256: [X]" in text and "SHA1: [ ]" in text
    assert "Part A" in text and "Part B" in text and "Time (IST)" in text and "Place" in text
    assert "[See section 63(4)(c)]" in text and "(Hash report to be enclosed with the certificate.)" in text
    assert "____" in text  # blank lines for declarations, names, designations, signatures and places
    assert "I, the undersigned" not in text and "hereby certify" not in text.lower()  # no form wording from memory
    assert "IST" in text
    lowered = text.lower()
    assert not [b for b in BANNED if b in lowered]
    assert "Draft for officer review. Not a certificate." in text


def test_one_draft_per_version(world: World) -> None:
    a, b = s63(world), s63(world, SHO)
    assert a.status_code == 201 and b.status_code == 200 and a.json()["report_id"] == b.json()["report_id"]
    assert s63(world, version=2).status_code == 404
    [ev] = world.api.events("report.generated")
    assert ev.details["kind"] == "section63" and ev.details["verification_id"] is None


def test_a_draft_verifies_and_a_changed_byte_fails(world: World) -> None:
    rep = s63(world).json()
    v = world.api.client.get(f"/reports/{rep['report_id']}/verify", headers=world.api.as_user(*SHO)).json()
    assert v["ok"] is True
    pdf = download(world, rep["report_id"])
    bad = bytearray(pdf)
    bad[100] ^= 0x20
    assert not sign.check_report(rep["manifest"], bytes(bad), rep["signature"], public_keys(world)).ok
    assert sign.check_report(rep["manifest"], pdf, rep["signature"], public_keys(world)).ok


# ---- text safety, labels, the table ------------------------------------------------------------------------------

def test_text_a_pdf_font_cannot_draw_is_shown_as_code_points() -> None:
    from app.reports.render import esc

    assert esc("क & <b>") == "[U+0915] &amp; &lt;b&gt;" and esc("Rs 45,000/-") == "Rs 45,000/-"


def test_every_new_event_type_has_a_label() -> None:
    from app.custody.labels import LABELS

    for t in ("report.generated", "report.downloaded", "report.refused"):
        assert t in EVENT_TYPES and t in LABELS


def test_the_reports_table_has_no_update_path_in_the_code() -> None:
    src = "\n".join((ROOT / "app" / "reports" / n).read_text(encoding="utf-8") for n in ("service.py", "api.py", "models.py"))
    assert ".update(" not in src and "delete(" not in src and "setattr" not in src


def test_the_migration_takes_update_and_delete_away_from_the_app_role() -> None:
    text = (ROOT / "migrations" / "versions" / "0018_reports.py").read_text(encoding="utf-8")
    assert "REVOKE UPDATE, DELETE, TRUNCATE ON reports FROM pramaan_app" in text


def test_error_rates_come_from_results_md_section_7() -> None:
    """Phase 27: the report prints the numbers of the one test run, which are in RESULTS.md section 7 (the headline table)."""
    er = json.loads((ROOT / "app" / "reports" / "error_rates.json").read_text(encoding="utf-8"))
    results = (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    section = results[results.index("## 7. Final test results (Phase 27)"):]
    for key, text in (("tampered_caught", "0.873 (288 of 330"), ("major_caught", "0.894 (252 of 282"),
                      ("minor_caught", "0.750 (36 of 48"), ("false_alarm_on_equivalent", "0.301 (47 of 156"),
                      ("inconclusive_on_equivalent", "0.237 (37 of 156")):
        o = er["overall"][key]
        assert f"{o['rate']:.3f} ({o['count']} of {o['of']}" == text and text in section
    assert "simulated captures" in er["statement"] and "No real scans" in er["statement"]


# ---- the dashboard reads ----------------------------------------------------------------------------------------

def test_dashboard_reads_show_only_my_cases(world: World) -> None:
    api = world.api
    tampered(world)
    check_copy(world, seed=2)
    send(api, world.doc, [ORIGINAL])  # an exact copy: Identical
    docs = api.client.get("/documents", headers=api.as_user(*IO)).json()
    assert [d["title"] for d in docs] and docs[0]["case_number"]
    checks = api.client.get("/verifications", headers=api.as_user(*SHO)).json()
    assert {c["verdict"] for c in checks} == {"Tampered", "Equivalent", "Identical"}
    only = api.client.get("/verifications?verdict=Tampered", headers=api.as_user(*SHO)).json()
    assert [c["verdict"] for c in only] == ["Tampered"]
    assert api.client.get("/verifications?verdict=bogus", headers=api.as_user(*SHO)).status_code == 422
    for user in (OUTSIDER,):
        api.account(*user)
        assert api.client.get("/documents", headers=api.as_user(*user)).json() == []
        assert api.client.get("/verifications", headers=api.as_user(*user)).json() == []
    for user in (AUDITOR, ADMIN):
        api.account(*user)
        for path in ("/documents", "/verifications", "/reports"):
            assert api.client.get(path, headers=api.as_user(*user)).status_code == 403


def test_open_qr_requests_are_listed_for_io_and_supervisor_until_decided(world: World) -> None:
    api = world.api
    r = api.client.post(f"/documents/{world.doc}/versions/1/qr-copy-requests", headers=api.as_user(*IO),
                        json={"reason": "Court needs a copy"})
    assert r.status_code == 201
    for user in (SHO, IO):
        [q] = api.client.get("/qr-copy-requests", headers=api.as_user(*user)).json()
        assert q["requested_by"] == IO[0] and q["reason"] == "Court needs a copy" and q["title"]
    assert api.client.get("/qr-copy-requests", headers=api.as_user(*CLERK)).status_code == 403
    api.account(*OUTSIDER)
    assert api.client.get("/qr-copy-requests", headers=api.as_user(*OUTSIDER)).json() == []
    api.client.post(f"/qr-copy-requests/{r.json()['id']}/decline", headers=api.as_user(*SHO), json={"note": "later"})
    assert api.client.get("/qr-copy-requests", headers=api.as_user(*SHO)).json() == []


def test_the_admin_reads_service_health_and_nobody_else_does(world: World) -> None:
    api = world.api
    api.account(*ADMIN)
    r = api.client.get("/admin/health", headers=api.as_user(*ADMIN))
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["ok"] is True and "version" in r.json()
    for user in (IO, SHO, CLERK, AUDITOR):
        assert api.client.get("/admin/health", headers=api.as_user(*user)).status_code == 403


def test_custody_search_gives_the_log_index_or_none(world: World) -> None:
    api = world.api
    api.account(*AUDITOR)
    out = api.client.get("/custody/events?limit=5", headers=api.as_user(*AUDITOR)).json()
    assert out["events"] and all("log_index" in e and e["log_index"] is None for e in out["events"])  # nothing sequenced yet
