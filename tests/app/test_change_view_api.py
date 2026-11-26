"""Change view endpoints (Phase 9): the copy's field map, old and new text of each change, the
copy's page images, and upright previews of phone photos."""

from __future__ import annotations

import dataclasses
import io

from PIL import Image
from sqlalchemy import func, select

from app.evidence.pages import to_png
from app.legalhash.models import DONE
from app.verify.models import CandidateFieldMap
from app.verify.values import change_values

from .conftest import Api
from .test_intake_api import IO, add
from .test_ui_endpoints import AUDITOR, CLERK, STRANGER, get, png_size
from .test_verify_api import LinesEngine, api, copy_png, send, stored_original, verify, work  # noqa: F401

FIR_CHANGED = LinesEngine({"0142/2026": "0143/2026"})


def count_maps(api: Api) -> int:
    with api.sf() as s:
        return s.scalar(select(func.count()).select_from(CandidateFieldMap))  # type: ignore[return-value]


# ---- old and new values -------------------------------------------------------------------

def test_a_tampered_copy_shows_the_old_and_new_text_and_the_view_is_logged(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, FIR_CHANGED)
    assert out["verdict"]["verdict"] == "Tampered" and count_maps(api) == 1
    r = get(api, f"/verifications/{out['verification_id']}/values")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True
    [ch] = body["changes"]
    assert ch == {"original": ["0142/2026"], "candidate": ["0143/2026"]}
    [ev] = api.events("verdict.values_viewed")
    assert ev.details == {"candidate_id": out["verification_id"], "verdict_id": out["verdict"]["verdict_id"]}


def test_the_verdict_record_still_holds_no_values(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, FIR_CHANGED)
    assert "0143/2026" not in repr(out["verdict"]["record"]) and "0142/2026" not in repr(out["verdict"]["record"])


def test_values_of_could_not_verify_items_are_shown_too(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, LinesEngine({"0142/2026": "0143/2026"}, conf={"0143/2026": 0.4}))
    assert out["verdict"]["verdict"] == "Inconclusive"
    body = get(api, f"/verifications/{out['verification_id']}/values").json()
    assert body["changes"] == [] and body["could_not_verify"][0]["candidate"] == ["0143/2026"]


def test_copies_that_are_not_compared_have_no_values(api: Api) -> None:
    _, doc = stored_original(api)
    redacted = send(api, doc, [copy_png()], redacted=True).json()["verification_id"]  # Not supported at once
    r = send(api, doc, [copy_png(bar=True)])  # a redaction box found by the worker
    assert work(api) == DONE
    found = r.json()["verification_id"]
    for vid in (redacted, found):
        assert get(api, f"/verifications/{vid}/values").json() == {
            "verification_id": vid, "available": False, "changes": [], "could_not_verify": []}
    assert count_maps(api) == 0 and api.events("verdict.values_viewed") == []


def test_a_rerun_keeps_its_own_field_map(api: Api) -> None:
    _, doc = stored_original(api)
    out = verify(api, doc, FIR_CHANGED)
    assert api.client.post(f"/verifications/{out['verification_id']}/rerun", headers=api.as_user(*IO)).status_code == 202
    assert work(api, FIR_CHANGED) == DONE
    assert count_maps(api) == 2


def test_values_need_the_same_access_as_the_original_fields(api: Api) -> None:
    case_id, doc = stored_original(api)
    add(api, case_id, *CLERK)
    add(api, case_id, *AUDITOR)
    vid = verify(api, doc, FIR_CHANGED)["verification_id"]
    assert get(api, f"/verifications/{vid}/values", CLERK).status_code == 200
    assert get(api, f"/verifications/{vid}/values", AUDITOR).status_code == 403
    assert get(api, f"/verifications/{vid}/values", STRANGER).status_code == 403
    assert get(api, "/verifications/00000000-0000-0000-0000-000000000000/values").status_code == 404


def test_change_values_matches_entries_by_key_page_and_boxes() -> None:
    entry = {"field": "fir_number", "page": 1, "boxes": [[1, 1, 2, 3, 4]], "raw": "12/2026"}
    other = {"field": "fir_number", "page": 1, "boxes": [[1, 9, 9, 9, 9]], "raw": "13/2026"}
    ent = {"type": "date", "page": 2, "boxes": [[2, 5, 5, 6, 6]], "raw": "1 May 2026"}
    rec = {"changes": [{"key": "fir_number", "original": [entry], "candidate": [other]},
                       {"key": "narrative", "original": [ent], "candidate": []}],
           "could_not_verify": [{"key": "fir_number", "original": [], "candidate": [{**entry, "page": 3}]}]}
    out = change_values(rec, {"fields": [entry], "entities": [ent]}, {"fields": [other], "entities": []})
    assert out == {"changes": [{"original": ["12/2026"], "candidate": ["13/2026"]},
                               {"original": ["1 May 2026"], "candidate": []}],
                   "could_not_verify": [{"original": [], "candidate": [None]}]}  # no match: None, never a guess


# ---- the copy's pages ---------------------------------------------------------------------

def test_a_page_of_the_copy_is_a_png_and_is_logged(api: Api) -> None:
    _, doc = stored_original(api)
    vid = verify(api, doc, FIR_CHANGED)["verification_id"]
    r = get(api, f"/verifications/{vid}/pages/1")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store" and r.headers["x-pramaan-orientation"] == "1"
    png_size(r.content)
    [ev] = api.events("candidate.page_viewed")
    assert ev.details == {"candidate_id": vid, "page": 1}


def test_pages_of_a_photo_set_follow_the_order_sent(api: Api) -> None:
    _, doc = stored_original(api)
    small = io.BytesIO()
    Image.new("RGB", (300, 200), "white").save(small, "PNG")
    r = send(api, doc, [copy_png(), small.getvalue()])
    assert r.status_code == 202, r.text
    vid = r.json()["verification_id"]
    first, second = (png_size(get(api, f"/verifications/{vid}/pages/{n}").content) for n in (1, 2))
    assert second == (300, 200) and first != second
    assert get(api, f"/verifications/{vid}/pages/3").status_code == 404
    assert get(api, f"/verifications/{vid}/pages/0").status_code == 404


def test_an_identical_copy_has_no_stored_pages(api: Api) -> None:
    from .test_verify_api import ORIGINAL
    _, doc = stored_original(api)
    vid = send(api, doc, [ORIGINAL]).json()["verification_id"]
    r = get(api, f"/verifications/{vid}/pages/1")
    assert r.status_code == 404 and r.json()["error"] == "page_not_found"


def test_copy_pages_need_access_and_unchanged_bytes(api: Api) -> None:
    case_id, doc = stored_original(api)
    add(api, case_id, *AUDITOR)
    vid = verify(api, doc, FIR_CHANGED)["verification_id"]
    assert get(api, f"/verifications/{vid}/pages/1", AUDITOR).status_code == 403
    assert get(api, f"/verifications/{vid}/pages/1", STRANGER).status_code == 403
    for key, versions in api.store._objects.items():  # bytes changed behind the system's back
        if key.startswith("candidates/"):
            versions[:] = [dataclasses.replace(v, data=b"changed") for v in versions]
    r = get(api, f"/verifications/{vid}/pages/1")
    assert r.status_code == 409 and r.json()["error"] == "candidate_changed"


# ---- upright previews ---------------------------------------------------------------------

def test_a_photo_with_exif_rotation_is_previewed_upright_and_says_so() -> None:
    img = Image.new("RGB", (400, 300), "white")  # stored landscape, shown portrait (orientation 6)
    exif = img.getexif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif.tobytes())
    p = to_png(buf.getvalue(), "image/jpeg", 1)
    assert p.orientation == 6 and png_size(p.png) == (300, 400)
    plain = io.BytesIO()
    img.save(plain, "PNG")
    p = to_png(plain.getvalue(), "image/png", 1)
    assert p.orientation == 1 and png_size(p.png) == (400, 300)


def test_verify_jobs_are_not_listed_or_served_as_ocr_jobs(api: Api) -> None:
    """Found on the Phase 9 phone screenshots: the document page took the newest job of the
    version, a verify job, as its reading and said the field map was missing."""
    _, doc = stored_original(api)
    verify(api, doc, FIR_CHANGED)
    jobs = get(api, f"/documents/{doc}/ocr-jobs").json()
    assert [j["status"] for j in jobs] == ["done"]  # the OCR job only (before the fix: two)
    with api.sf() as s:
        from app.legalhash.models import ProcessingJob
        vjob = s.scalar(select(ProcessingJob).where(ProcessingJob.kind == "verify"))
    assert get(api, f"/ocr-jobs/{vjob.id}").status_code == 404
