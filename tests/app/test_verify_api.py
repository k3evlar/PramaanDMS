"""Verify API and worker job (Phase 8): every verdict on crafted samples, re-runs, access, refusals.

The original is a synthetic page read by a fixed fake engine (FirEngine); a candidate is read by
an engine that returns chosen words, so each test decides exactly what the copy "says".
"""

from __future__ import annotations

import io
import uuid
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw
from sqlalchemy import func, select

from app.evidence.models import StorageObject, Verdict
from app.legalhash.models import DONE, FAILED, ProcessingJob
from app.verify.task import run_verify

from .conftest import Api
from .test_intake_api import IO, add, new_case, upload
from .test_ocr_jobs import FIELD_KEY, FIR_LINES, FirEngine, run_with_key
from .test_preprocess import page


def png(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


ORIGINAL = png(page())


def copy_png(seed: int = 1, bar: bool = False) -> bytes:
    """Same page with a few pixels changed (a different file, same text), or with a black bar."""
    img = page()
    img[5 + seed, 5:9] = 0
    if bar:
        im = Image.fromarray(img)
        h, w = img.shape[:2]
        ImageDraw.Draw(im).rectangle([int(w * 0.3), int(h * 0.5), int(w * 0.6), int(h * 0.515)], fill="black")
        img = np.asarray(im).copy()
    return png(img)


class LinesEngine(FirEngine):
    """FirEngine with replaced lines and an optional confidence per word text."""

    def __init__(self, replace: dict[str, str] | None = None, conf: dict[str, float] | None = None) -> None:
        self.replace, self.conf = replace or {}, conf or {}

    def recognize(self, gray):  # type: ignore[no-untyped-def]
        from app.legalhash.ocr import RawWord
        out = []
        for line_no, (text, x, y) in enumerate(FIR_LINES):
            for part in self.replace.get(text, text).split(" "):
                w = 10.0 * len(part)
                out.append(RawWord(part, self.conf.get(part, 0.97), ((x, y), (x + w, y), (x + w, y + 18), (x, y + 18)),
                                   line_no, 0))
                x += w + 10
        return out


@pytest.fixture
def api(make_api) -> Api:  # type: ignore[no-untyped-def]
    return make_api(max_upload_bytes=4 * 1024 * 1024, max_image_pixels=2_000_000)


def stored_original(api: Api, read: bool = True) -> tuple[str, str]:
    case_id = new_case(api)
    r = upload(api, case_id, ORIGINAL, name="fir.png")
    assert r.status_code == 201, r.text
    doc = r.json()["document_id"]
    if read:
        job = api.client.post(f"/documents/{doc}/versions/1/ocr", headers=api.as_user(*IO)).json()["job_id"]
        assert run_with_key(api, job) == DONE
    return case_id, doc


def send(api: Api, doc: str, files: list[bytes], user: tuple[str, str] = IO, redacted: bool = False,
         names: list[str] | None = None):  # type: ignore[no-untyped-def]
    names = names or [f"page{i}.png" for i in range(len(files))]
    return api.client.post(f"/documents/{doc}/versions/1/verify", headers=api.as_user(*user),
                           data={"redacted": "true" if redacted else "false"},
                           files=[("files", (n, f, "application/octet-stream")) for n, f in zip(names, files)])


def work(api: Api, engine: Any = None, key: bytes = FIELD_KEY) -> str:
    job = api.verify_queued.pop(0)
    return run_verify(job, api.sf, api.store, key, "abc123", get_engine=lambda name: engine or FirEngine(),
                      get_orientation=None)


def result(api: Api, vid: str, user: tuple[str, str] = IO) -> dict[str, Any]:
    r = api.client.get(f"/verifications/{vid}", headers=api.as_user(*user))
    assert r.status_code == 200, r.text
    return r.json()


def verify(api: Api, doc: str, engine: Any = None, files: list[bytes] | None = None) -> dict[str, Any]:
    r = send(api, doc, files or [copy_png()])
    assert r.status_code == 202, r.text
    assert work(api, engine) == DONE
    return result(api, r.json()["verification_id"])


def test_an_exact_copy_is_identical_at_once_and_nothing_is_stored(api: Api) -> None:
    _, doc = stored_original(api)
    before = api.sf().scalar(select(func.count()).select_from(StorageObject))
    r = send(api, doc, [ORIGINAL])
    assert r.status_code == 201, r.text
    out = r.json()
    assert (out["status"], out["verdict"]["verdict"], out["verdict"]["severity"]) == ("done", "Identical", "None")
    assert out["verdict"]["record"]["rule"] == "sha256_match" and api.verify_queued == []
    assert api.sf().scalar(select(func.count()).select_from(StorageObject)) == before
    [ev] = api.events("verify.requested")
    assert ev.details["identical"] is True and ev.details["candidate_sha256"] == out["candidate_sha256"]


def test_a_different_file_with_the_same_fields_is_equivalent(api: Api) -> None:
    _, doc = stored_original(api)
    r = send(api, doc, [copy_png()])
    assert r.status_code == 202 and r.json()["status"] == "queued" and r.json()["verdict"] is None
    assert work(api) == DONE
    out = result(api, r.json()["verification_id"])
    v = out["verdict"]
    assert (out["status"], v["verdict"], v["severity"], v["record"]["changes"]) == ("done", "Equivalent", "None", [])
    rec = v["record"]
    assert rec["thresholds"]["min_conf"] > 0 and rec["versions"]["git_commit"] == "abc123"
    assert rec["versions"]["key_id"].startswith("hk1:") and rec["versions"]["verify_rules"] == "1"
    assert rec["original"]["page_count"] == 1 and rec["candidate"]["pages"][0]["width"] > 0


def test_a_changed_fir_number_is_tampered_major_with_field_and_location(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, LinesEngine({"0142/2026": "0143/2026"}))
    v = out["verdict"]
    assert (v["verdict"], v["severity"]) == ("Tampered", "Major")
    [ch] = v["record"]["changes"]
    assert ch["key"] == "fir_number" and ch["kind"] == "field_changed"
    assert ch["candidate"][0]["page"] == 1 and len(ch["candidate"][0]["boxes"][0]) == 5
    assert "0143" not in str(v["record"]) and "0142" not in str(v["record"])  # no values in the record


def test_an_unreadable_changed_value_is_inconclusive(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, LinesEngine({"0142/2026": "0148/2026"}, conf={"0148/2026": 0.4}))
    v = out["verdict"]
    assert (v["verdict"], v["severity"], v["record"]["changes"]) == ("Inconclusive", "None", [])
    assert [u["key"] for u in v["record"]["could_not_verify"]] == ["fir_number"]


def test_a_clear_edit_wins_over_an_unreadable_field(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, LinesEngine({"0142/2026": "0143/2026", "Rs 45,000/-": "Rs 46,000/-"},
                                       conf={"46,000/-": 0.3}))
    rec = out["verdict"]["record"]
    assert out["verdict"]["verdict"] == "Tampered"
    assert [c["key"] for c in rec["changes"]] == ["fir_number"]
    assert [u["key"] for u in rec["could_not_verify"]] == ["property_value"]


def test_a_missing_page_is_tampered_major(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, files=[copy_png(1), copy_png(2)])  # two page images for a one-page original
    assert (out["page_count"], out["verdict"]["verdict"], out["verdict"]["severity"]) == (2, "Tampered", "Major")
    assert out["verdict"]["record"]["changes"][0]["kind"] == "page_count"


def test_a_detected_redaction_is_not_supported_with_the_fixed_message(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, files=[copy_png(bar=True)])
    assert out["verdict"]["verdict"] == "Not supported" and out["verdict"]["record"]["rule"] == "redaction_detected"
    assert out["message"] == "Redacted copies are not supported in this version."
    assert out["verdict"]["record"]["redaction"]["boxes"][0][0] == 1


def test_a_declared_redaction_is_not_supported_at_once_and_the_copy_is_kept(api: Api) -> None:
    _, doc = stored_original(api)
    r = send(api, doc, [copy_png()], redacted=True)
    assert r.status_code == 201 and api.verify_queued == []
    assert r.json()["verdict"]["verdict"] == "Not supported" and r.json()["declared_redacted"] is True
    assert any(k.startswith("candidates/") for k in api.store._objects)


def test_candidate_files_are_stored_write_once(api: Api) -> None:
    _, doc = stored_original(api)
    send(api, doc, [copy_png(1), copy_png(2)])
    with api.sf() as s:
        objs = list(s.scalars(select(StorageObject).where(StorageObject.object_key.like("candidates/%"))))
    assert len(objs) == 2 and all(o.lock_mode == "COMPLIANCE" for o in objs)


def test_rerun_gives_the_same_record(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, LinesEngine({"0142/2026": "0143/2026"}))
    vid = out["verification_id"]
    r = api.client.post(f"/verifications/{vid}/rerun", headers=api.as_user(*IO))
    assert r.status_code == 202, r.text
    assert work(api, LinesEngine({"0142/2026": "0143/2026"})) == DONE
    [again] = result(api, vid)["reruns"]
    assert again["matches_first"] is True and again["differs_in"] == [] and again["rerun_of"] == out["verdict"]["verdict_id"]
    assert len(api.events("verify.rerun_requested")) == 1


def test_rerun_reports_a_difference(api: Api) -> None:
    _, doc = stored_original(api)
    vid = verify(api, doc)["verification_id"]
    api.client.post(f"/verifications/{vid}/rerun", headers=api.as_user(*IO))
    work(api, LinesEngine({"0142/2026": "0143/2026"}))  # as if the engine had changed
    [again] = result(api, vid)["reruns"]
    assert again["matches_first"] is False and "verdict" in again["differs_in"]


def test_rerun_of_an_identical_result_is_checked_at_once(api: Api) -> None:
    _, doc = stored_original(api)
    vid = send(api, doc, [ORIGINAL]).json()["verification_id"]
    r = api.client.post(f"/verifications/{vid}/rerun", headers=api.as_user(*IO))
    assert r.status_code == 201 and r.json()["reruns"][0]["matches_first"] is True


def test_rerun_before_a_result_is_refused(api: Api) -> None:
    _, doc = stored_original(api)
    vid = send(api, doc, [copy_png()]).json()["verification_id"]
    assert api.client.post(f"/verifications/{vid}/rerun", headers=api.as_user(*IO)).status_code == 409


def test_a_clerk_member_can_verify_but_auditors_and_outsiders_cannot(api: Api) -> None:
    case_id, doc = stored_original(api)
    add(api, case_id, "clerk.rao", "CLERK")
    add(api, case_id, "aud.iyer", "AUDITOR")
    assert send(api, doc, [ORIGINAL], user=("clerk.rao", "CLERK")).status_code == 201
    assert send(api, doc, [ORIGINAL], user=("aud.iyer", "AUDITOR")).status_code == 403
    assert send(api, doc, [ORIGINAL], user=("someone", "IO")).status_code == 403
    vid = send(api, doc, [ORIGINAL]).json()["verification_id"]
    assert api.client.get(f"/verifications/{vid}", headers=api.as_user("someone", "IO")).status_code == 403
    codes = [e.details["code"] for e in api.events("verify.rejected")]
    assert codes == ["role_not_allowed", "not_a_member"]


def test_the_original_must_be_read_first(api: Api) -> None:
    _, doc = stored_original(api, read=False)
    r = send(api, doc, [copy_png()])
    assert r.status_code == 409 and r.json()["error"] == "original_not_read"
    assert send(api, doc, [ORIGINAL]).status_code == 201  # an exact copy needs no reading


def test_mixed_and_bad_files_are_refused_and_logged(api: Api) -> None:
    from .samples import pdf
    _, doc = stored_original(api)
    r = send(api, doc, [pdf(), copy_png()], names=["a.pdf", "b.png"])
    assert r.status_code == 422 and r.json()["error"] == "mixed_files"
    r = send(api, doc, [b"not a document"], names=["x.png"])
    assert r.status_code == 415
    assert [e.details["code"] for e in api.events("verify.rejected")][0] == "mixed_files"


def test_viewing_a_result_is_logged(api: Api) -> None:
    _, doc = stored_original(api)
    vid = send(api, doc, [ORIGINAL]).json()["verification_id"]
    n = len(api.events("verdict.viewed"))
    result(api, vid)
    assert len(api.events("verdict.viewed")) == n + 1


def test_a_changed_stored_candidate_fails_the_job(api: Api) -> None:
    _, doc = stored_original(api)
    send(api, doc, [copy_png()])
    import dataclasses
    for key, versions in api.store._objects.items():  # simulate bytes changed behind the system's back
        if key.startswith("candidates/"):
            versions[:] = [dataclasses.replace(v, data=b"changed") for v in versions]
    status = work(api)
    with api.sf() as s:
        job = s.scalar(select(ProcessingJob).where(ProcessingJob.kind == "verify"))
    assert status == FAILED and "SHA-256" in (job.error or "")  # type: ignore[union-attr]


def test_a_different_field_key_fails_the_job(api: Api) -> None:
    _, doc = stored_original(api)
    send(api, doc, [copy_png()])
    assert work(api, key=b"k" * 32) == FAILED


def test_list_verifications_of_a_document(api: Api) -> None:
    _, doc = stored_original(api)
    send(api, doc, [ORIGINAL])
    send(api, doc, [copy_png()])
    rows = api.client.get(f"/documents/{doc}/verifications", headers=api.as_user(*IO)).json()
    assert [r["verdict"] for r in rows] == [None, "Identical"]


def test_verdict_rows_link_candidate_and_job(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc)
    with api.sf() as s:
        v = s.get(Verdict, uuid.UUID(out["verdict"]["verdict_id"]))
        assert v.candidate_id is not None and v.job_id is not None and v.created_by == IO[0]  # type: ignore[union-attr]
