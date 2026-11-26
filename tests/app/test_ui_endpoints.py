"""Endpoints added for the web UI: case members, OCR jobs per document, page previews."""

from __future__ import annotations

import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.evidence.models import StorageObject

from . import samples
from .conftest import Api
from .test_intake_api import IO, add, new_case, upload

CLERK = ("clerk.rao", "CLERK")
AUDITOR = ("aud.nair", "AUDITOR")
STRANGER = ("io.other", "IO")


@pytest.fixture
def api(make_api) -> Api:  # type: ignore[no-untyped-def]
    return make_api()


def uploaded(api: Api, data: bytes | None = None, name: str = "fir.pdf") -> tuple[str, str]:
    case_id = new_case(api)
    r = upload(api, case_id, data or samples.pdf(2), name=name)
    assert r.status_code == 201, r.text
    return case_id, r.json()["document_id"]


def get(api: Api, path: str, user: tuple[str, str] = IO):  # type: ignore[no-untyped-def]
    return api.client.get(path, headers=api.as_user(*user))


# ---- members ---------------------------------------------------------------------------

def test_members_are_listed_for_every_member_role_and_hidden_from_others(api: Api) -> None:
    case_id = new_case(api)
    add(api, case_id, *CLERK)
    add(api, case_id, *AUDITOR)
    want = [{"case_id": case_id, "user_id": u, "role": r} for u, r in (IO, CLERK, AUDITOR)]
    for user in (IO, CLERK, AUDITOR):
        assert get(api, f"/cases/{case_id}/members", user).json() == want
    assert get(api, f"/cases/{case_id}/members", STRANGER).status_code == 403


# ---- OCR jobs per document ---------------------------------------------------------------

def test_ocr_jobs_of_a_document_are_listed_newest_first_with_their_version(api: Api) -> None:
    _, doc = uploaded(api)
    assert get(api, f"/documents/{doc}/ocr-jobs").json() == []
    job = api.client.post(f"/documents/{doc}/versions/1/ocr", headers=api.as_user(*IO)).json()
    jobs = get(api, f"/documents/{doc}/ocr-jobs").json()
    assert [(j["job_id"], j["version_no"], j["status"]) for j in jobs] == [(job["job_id"], 1, "queued")]


def test_ocr_jobs_need_case_membership(api: Api) -> None:
    case_id, doc = uploaded(api)
    add(api, case_id, *AUDITOR)
    assert get(api, f"/documents/{doc}/ocr-jobs", STRANGER).status_code == 403
    assert get(api, f"/documents/{doc}/ocr-jobs", AUDITOR).status_code == 403  # auditors see no document data
    assert get(api, "/documents/00000000-0000-0000-0000-000000000000/ocr-jobs").status_code == 404


# ---- page previews ------------------------------------------------------------------------

def png_size(data: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(data)) as im:
        assert im.format == "PNG"
        return im.size


def test_pdf_page_preview_is_a_png_at_100_dpi_and_is_recorded(api: Api) -> None:
    _, doc = uploaded(api)
    r = get(api, f"/documents/{doc}/versions/1/pages/2")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store"
    w, h = png_size(r.content)
    assert abs(w - 595 * 100 / 72) <= 1 and abs(h - 842 * 100 / 72) <= 1  # A4 at 100 dpi (pdfium rounds up)
    events = api.events("document.page_viewed")
    assert len(events) == 1 and events[0].details == {"version_no": 1, "page": 2}


def test_image_preview_keeps_size_when_small_and_scales_down_when_large(make_api) -> None:  # type: ignore[no-untyped-def]
    api = make_api(max_image_pixels=5_000_000)
    _, small = uploaded(api, samples.png(size=(640, 480)), name="small.png")
    assert png_size(get(api, f"/documents/{small}/versions/1/pages/1").content) == (640, 480)
    _, big = uploaded(api, samples.png(size=(2000, 1000)), name="big.png")
    assert png_size(get(api, f"/documents/{big}/versions/1/pages/1").content) == (1400, 700)


def test_preview_checks_access_page_and_version(api: Api) -> None:
    case_id, doc = uploaded(api)
    add(api, case_id, *CLERK)
    assert get(api, f"/documents/{doc}/versions/1/pages/1", CLERK).status_code == 200
    assert get(api, f"/documents/{doc}/versions/1/pages/1", STRANGER).status_code == 403
    assert get(api, f"/documents/{doc}/versions/1/pages/3").status_code == 404
    assert get(api, f"/documents/{doc}/versions/1/pages/0").status_code == 404
    assert get(api, f"/documents/{doc}/versions/2/pages/1").status_code == 404


def test_preview_refuses_a_stored_original_that_changed(api: Api) -> None:
    _, doc = uploaded(api)
    with api.sf() as s:
        obj = s.scalar(select(StorageObject))
        for v in api.store._objects[obj.object_key]:  # an attacker with raw storage access
            v.data = v.data + b"x"
    r = get(api, f"/documents/{doc}/versions/1/pages/1")
    assert r.status_code == 409 and r.json()["error"] == "original_changed"
