"""Phase 6 step 5: OCR as a background job (API, job states, retries, storage checks).

The API is the real app on SQLite with the in-memory write-once store. The worker side is
`run_job` called directly with a fake engine (the real engines run in the worker image).
"""

from __future__ import annotations

import io
import uuid

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import func, select

from app.evidence.models import DocumentVersion, StorageObject
from app.evidence.storage import StorageError
from app.legalhash.derived import InMemoryDerivedStore
from app.legalhash.models import DONE, FAILED, LOW_QUALITY_INPUT, QUEUED, OcrResult, ProcessingJob
from app.legalhash.ocr_task import run_job

from .conftest import Api
from .test_intake_api import IO, add, new_case, upload
from .test_ocr import DotEngine
from .test_preprocess import page

CLERK = ("clerk.rao", "CLERK")


def png(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def api(make_api) -> Api:  # type: ignore[no-untyped-def]
    return make_api(max_upload_bytes=4 * 1024 * 1024, max_image_pixels=2_000_000)


def uploaded(api: Api, data: bytes | None = None) -> tuple[str, str]:
    case_id = new_case(api)
    r = upload(api, case_id, data or png(page()), name="page.png")
    assert r.status_code == 201, r.text
    return case_id, r.json()["document_id"]


def ask(api: Api, doc_id: str, user: tuple[str, str] = IO, version_no: int = 1):  # type: ignore[no-untyped-def]
    return api.client.post(f"/documents/{doc_id}/versions/{version_no}/ocr", headers=api.as_user(*user))


def run(api: Api, job_id: str, derived: InMemoryDerivedStore | None = None, engine=None) -> str:  # type: ignore[no-untyped-def]
    return run_job(uuid.UUID(job_id), api.sf, api.store, derived or InMemoryDerivedStore(),
                   get_engine=lambda name: engine or DotEngine(), get_orientation=None)


def test_request_queues_a_job_and_returns_202_without_waiting(api: Api) -> None:
    _, doc = uploaded(api)
    r = ask(api, doc)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == QUEUED and body["engine"] == "ppocrv5_mobile" and body["result"] is None
    assert api.queued == [uuid.UUID(body["job_id"])]
    assert [e.details["queued"] for e in api.events("ocr.requested")] == [True]


def test_asking_again_returns_the_same_job_and_does_not_queue_twice(api: Api) -> None:
    _, doc = uploaded(api)
    a, b = ask(api, doc).json(), ask(api, doc).json()
    assert a["job_id"] == b["job_id"]
    assert len(api.queued) == 1
    with api.sf() as s:
        assert s.scalar(select(func.count()).select_from(ProcessingJob)) == 1


def test_only_upload_roles_can_request_and_readers_can_check(api: Api) -> None:
    case_id, doc = uploaded(api)
    add(api, case_id, *CLERK)
    assert ask(api, doc, CLERK).status_code == 403
    job = ask(api, doc).json()["job_id"]
    assert api.client.get(f"/ocr-jobs/{job}", headers=api.as_user(*CLERK)).status_code == 200
    stranger = ("io.other", "IO")
    assert api.client.get(f"/ocr-jobs/{job}", headers=api.as_user(*stranger)).status_code == 403
    assert ask(api, doc, stranger).status_code == 403


def test_unknown_document_or_version_is_404(api: Api) -> None:
    _, doc = uploaded(api)
    assert ask(api, str(uuid.uuid4())).status_code == 404
    assert ask(api, doc, version_no=7).status_code == 404


def test_job_runs_stores_result_and_cleaned_images(api: Api) -> None:
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    derived = InMemoryDerivedStore()
    assert run(api, job, derived) == DONE
    st = api.client.get(f"/ocr-jobs/{job}", headers=api.as_user(*IO)).json()
    assert st["status"] == DONE and st["attempts"] == 1 and st["error"] is None
    assert st["result"]["page_count"] == 1 and st["result"]["word_count"] == 2
    res = api.client.get(f"/ocr-jobs/{job}/result", headers=api.as_user(*IO)).json()
    assert res["schema_version"] == "1" and res["engine"]["name"] == "dot"
    key = res["pages"][0]["cleaned_image_key"]
    assert key in derived.objects and derived.objects[key].startswith(b"\x89PNG")
    with api.sf() as s:
        v = s.scalar(select(DocumentVersion))
        assert key.startswith(f"ocr/{v.id}/")
        assert api.store.read(s.get(StorageObject, v.storage_object_id).object_key,
                              s.get(StorageObject, v.storage_object_id).version_id) == png(page())  # original untouched


def test_result_is_409_until_the_job_finishes(api: Api) -> None:
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    r = api.client.get(f"/ocr-jobs/{job}/result", headers=api.as_user(*IO))
    assert r.status_code == 409


def test_running_a_finished_job_again_changes_nothing(api: Api) -> None:
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    run(api, job)
    assert run(api, job) == DONE
    with api.sf() as s:
        assert s.scalar(select(func.count()).select_from(OcrResult)) == 1
        assert s.get(ProcessingJob, uuid.UUID(job)).attempts == 1


def test_storage_outage_is_retried_then_succeeds_with_the_same_output(api: Api) -> None:
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    derived = InMemoryDerivedStore()
    derived.fail_next_put = True
    with pytest.raises(StorageError):
        run(api, job, derived)
    with api.sf() as s:
        j = s.get(ProcessingJob, uuid.UUID(job))
        assert j.status == QUEUED and "will retry" in j.error
    assert run(api, job, derived) == DONE
    first = dict(derived.objects)
    # A separate run of the same input gives the same cleaned image bytes.
    other = InMemoryDerivedStore()
    _, doc2 = uploaded(api)
    job2 = ask(api, doc2).json()["job_id"]
    run(api, job2, other)
    assert list(first.values()) == list(other.objects.values())


def test_changed_original_fails_the_job(api: Api) -> None:
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    with api.sf() as s:
        obj = s.scalar(select(StorageObject))
        for v in api.store._objects[obj.object_key]:  # an attacker with raw storage access
            v.data = v.data + b"x"
    assert run(api, job) == FAILED
    st = api.client.get(f"/ocr-jobs/{job}", headers=api.as_user(*IO)).json()
    assert st["status"] == FAILED and "SHA-256" in st["error"]


def test_engine_crash_fails_with_a_message_free_of_document_data(api: Api) -> None:
    class Boom(DotEngine):
        def recognize(self, gray):  # type: ignore[no-untyped-def]
            raise RuntimeError("Suresh Yadav 142/2026")

    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    assert run(api, job, engine=Boom()) == FAILED
    err = api.client.get(f"/ocr-jobs/{job}", headers=api.as_user(*IO)).json()["error"]
    assert err == "OCR failed (RuntimeError)" and "Suresh" not in err


def test_failed_job_is_requeued_by_a_new_request(api: Api) -> None:
    _, doc = uploaded(api)
    job = ask(api, doc).json()["job_id"]
    with api.sf() as s, s.begin():
        s.get(ProcessingJob, uuid.UUID(job)).status = FAILED
    again = ask(api, doc).json()
    assert again["job_id"] == job and again["status"] == QUEUED
    assert api.queued == [uuid.UUID(job), uuid.UUID(job)]


def test_low_quality_photo_finishes_as_low_quality_input(api: Api) -> None:
    rng = np.random.default_rng(5)
    _, doc = uploaded(api, png(rng.integers(0, 256, size=(900, 700, 3), dtype=np.uint8)))
    job = ask(api, doc).json()["job_id"]
    assert run(api, job) == LOW_QUALITY_INPUT
    st = api.client.get(f"/ocr-jobs/{job}", headers=api.as_user(*IO)).json()
    assert st["status"] == LOW_QUALITY_INPUT and st["result"]["low_quality_pages"] == [1]
