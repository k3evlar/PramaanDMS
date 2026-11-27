"""Phase 23 on a real document: the real OCR engine, the real Legal Hash models, a real QR, a phone-like capture.

A dataset FIR is uploaded and read, a Supervisor issues a QR-sealed copy, the PDF is drawn to an image and put
through the Phase 10 capture simulation (perspective, light, blur, noise, JPEG). The public check then reads the
QR in the photo and compares the content with the sealed version. Slow (about a minute): real models run.
Skipped when the model files or the dataset are not on disk.
"""

from __future__ import annotations

import io
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app.config import Settings
from app.crypto.keys import SEAL_KEY_NAME, LocalKeyService
from app.evidence.scan import CleanScanner
from app.evidence.storage import InMemoryObjectStore
from app.legalhash.derived import InMemoryDerivedStore
from app.legalhash.models import DONE
from app.legalhash.ocr_task import engine_for, run_job
from app.main import create_app
from app.verify import qr
from app.verify.copies_models import PublicCheckResult
from app.verify.public_task import run_public_check
from app.verify.scratch import InMemoryScratch

from .conftest import Api, settings_kwargs, sqlite_sessions
from .test_ocr_jobs import FIELD_KEY

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "models"
DATASET = ROOT / "dataset_v3"
IO, SHO, CLERK = ("io.real", "IO"), ("sho.real", "SUPERVISOR"), ("clerk.real", "CLERK")
BASE_VERSION = "FIR-0001-95f1d2e8a2"  # an unchanged FIR of the validation split
TAMPERED_VERSION = "FIR-0001-3cc4ab61fc"  # the same FIR with its date of report changed (dataset tampering tool)

OCR_MODELS = Path(os.environ.get("PRAMAAN_OCR_MODEL_DIR") or ROOT / ".tools" / "ocr-models")
# python app/legalhash/ocr_models.py fetch .tools/ocr-models  (the same pinned download the worker image makes)
pytestmark = pytest.mark.skipif(
    not (MODELS / "field_tagger").is_dir() or not (DATASET / "labels.json").is_file() or not OCR_MODELS.is_dir(),
    reason="the OCR models, the Legal Hash models or the dataset are not on this machine")
os.environ.setdefault("PRAMAAN_OCR_MODEL_DIR", str(OCR_MODELS))

# One phone-like capture: A4 on a desk, a little perspective, daylight with a gradient, blur, sensor noise, JPEG.
PHONE = {"version": "1", "seed": 7, "kind": "photo", "ops": [
    {"op": "perspective", "params": {"seed": 11, "margin": 1.08, "jitter": [0.01, -0.008, 0.006, 0.01, -0.01, 0.006, 0.008, -0.007],
                                     "angle": 2.0, "desk": [120.0, 105.0, 90.0]}},
    {"op": "lighting", "params": {"kind": "daylight", "gain": 0.95, "gx": 0.1, "gy": -0.1, "vignette": 0.15,
                                  "cast": [1.04, 1.0, 0.93], "bands": 4.0}},
    {"op": "blur", "params": {"kind": "gauss", "sigma": 0.7}},
    {"op": "noise", "params": {"seed": 5, "sigma": 2.0, "shot": 0.1}},
    {"op": "jpeg", "params": {"quality": 75}}]}


@dataclass
class Real:
    api: Api
    ks: LocalKeyService
    runtime: Any
    doc: str
    job: str
    copy_id: str
    pdf: bytes
    scale: float = 3.0  # about 216 dpi: a phone photo of an A4 page has more pixels than that


def _version(version_id: str) -> dict[str, Any]:
    return next(v for v in json.loads((DATASET / "labels.json").read_text(encoding="utf-8"))["versions"]
                if v["version_id"] == version_id)


def dataset_pdf(version_id: str) -> bytes:
    return (DATASET / _version(version_id)["files"]["digital"]).read_bytes()


@pytest.fixture(scope="module")
def real() -> Real:
    from app.legalhash.runtime import load_runtime

    runtime = load_runtime(str(MODELS))
    ks = LocalKeyService()
    sf, store, scratch, queued, public_queued, verify_queued = (sqlite_sessions(), InMemoryObjectStore(), InMemoryScratch(), [], [], [])
    app = create_app(Settings(**settings_kwargs(dev_identity=True, seal_at_intake=True, public_checks_per_minute=600,
                                                auth_secret_key="test-only-auth-key-" + "x" * 32,
                                                max_upload_bytes=8 * 1024 * 1024, public_max_upload_bytes=8 * 1024 * 1024,
                                                max_pages=5, max_image_pixels=16_000_000)),
                     checks={}, session_factory=sf, object_store=store, enqueue_ocr=queued.append,
                     enqueue_verify=verify_queued.append, enqueue_seal=lambda _: None, enqueue_public=public_queued.append,
                     scratch=scratch, key_service=ks, scanner=CleanScanner(),
                     quarantine_store=InMemoryObjectStore("pramaan-quarantine"))
    from fastapi.testclient import TestClient

    api = Api(TestClient(app, raise_server_exceptions=False), store, sf, queued, verify_queued, [], public_queued, scratch, ks)
    for u, r in (IO, SHO, CLERK):
        api.account(u, r)
    case_id = api.client.post("/cases", json={"title": "Real document case"}, headers=api.as_user(*IO)).json()["id"]
    for u, r in (SHO, CLERK):
        assert api.client.post(f"/cases/{case_id}/members", json={"user_id": u, "role": r},
                               headers=api.as_user(*IO)).status_code == 201
    up = api.client.post(f"/cases/{case_id}/documents", headers=api.as_user(*IO),
                         data={"doc_type": "FIR", "title": "FIR of the real test"},
                         files={"file": ("fir.pdf", dataset_pdf(BASE_VERSION), "application/pdf")})
    assert up.status_code == 201, up.text
    doc = up.json()["document_id"]
    job = api.client.post(f"/documents/{doc}/versions/1/ocr", headers=api.as_user(*IO)).json()["job_id"]
    assert run_job(uuid.UUID(job), sf, store, InMemoryDerivedStore(), field_key=FIELD_KEY, runtime=runtime,
                   get_orientation=None) == DONE
    issued = api.client.post(f"/documents/{doc}/versions/1/qr-copies", headers=api.as_user(*SHO),
                             json={"reason": "Copy for the real test"})
    assert issued.status_code == 201, issued.text
    copy_id = issued.json()["copy_id"]
    pdf = api.client.get(f"/qr-copies/{copy_id}/download", headers=api.as_user(*CLERK)).content
    return Real(api, ks, runtime, doc, job, copy_id, pdf)


def pages_of(pdf: bytes) -> int:
    d = pdfium.PdfDocument(pdf)
    try:
        return len(d)
    finally:
        d.close()


def render(pdf: bytes, scale: float = 2.0, page: int = 0) -> np.ndarray:
    d = pdfium.PdfDocument(pdf)
    try:
        return np.asarray(d[page].render(scale=scale).to_pil().convert("RGB")).copy()
    finally:
        d.close()


def phone(img: np.ndarray) -> bytes:
    from ml.data.augment.pipeline import apply, encode

    return encode(apply(img, PHONE))


def pen_edit(img: np.ndarray, box: list[float], text: str) -> np.ndarray:
    """White-out a field and write other characters over it with a dark blue pen-like stroke."""
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = (int(v) for v in box)
    pad = 3
    d.rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad], fill=(250, 250, 250))
    font = ImageFont.load_default(size=max(12, int((y1 - y0) * 1.1)))
    d.text((x0, y0 - 1), text, fill=(25, 35, 120), font=font)
    return np.asarray(im).copy()


def photos(pdf: bytes, scale: float = 2.0, edit: dict[int, np.ndarray] | None = None) -> list[bytes]:
    """A phone photo of every page of a PDF (a page can be replaced by an edited drawing)."""
    return [phone((edit or {}).get(i, render(pdf, scale, i))) for i in range(pages_of(pdf))]


def public_check(r: Real, shots: list[bytes]) -> dict[str, Any]:
    resp = r.api.client.post("/public/checks", files=[("files", (f"photo{i}.jpg", s, "image/jpeg")) for i, s in enumerate(shots)])
    assert resp.status_code == 202, resp.text
    check_id = r.api.public_queued.pop(0)
    run_public_check(check_id, r.api.sf, r.api.store, r.api.scratch, lambda: r.ks.public_keys(SEAL_KEY_NAME), FIELD_KEY,
                     "real-test", get_engine=engine_for, get_orientation=None, runtime=r.runtime)
    out = r.api.client.get(f"/public/checks/{resp.json()['token']}").json()
    assert out["status"] == "done", out
    return out


def staff_changes(r: Real) -> list[dict[str, Any]]:
    with r.api.sf() as s:
        cid = s.scalars(select(PublicCheckResult).order_by(PublicCheckResult.created_at.desc())).first().candidate_id
    v = r.api.client.get(f"/verifications/{cid}", headers=r.api.as_user(*CLERK)).json()
    return v["verdict"]["record"]["changes"] if v["verdict"] else []


def field_box(r: Real, name: str) -> tuple[list[float], dict[str, Any]]:
    fields = r.api.client.get(f"/ocr-jobs/{r.job}/fields", headers=r.api.as_user(*IO)).json()["fields"]
    f = next(x for x in fields if x["field"] == name)
    page, *box = f["boxes"][0]
    return [float(v) for v in box], {"page": page, **f}


def test_the_issued_copy_reads_back_in_a_phone_photo(real: Real) -> None:
    for photo in photos(real.pdf, real.scale):  # the QR is on every page
        [text] = qr.read_qr_texts(np.asarray(Image.open(io.BytesIO(photo)).convert("L")))
        p = qr.parse(text)
        assert p is not None and p.copy_id == real.copy_id


def test_a_phone_photo_of_the_untouched_copy_matches(real: Real) -> None:
    out = public_check(real, photos(real.pdf, real.scale))
    assert out["outcome"] == "match" and out["message"] == "This copy matches the sealed record.", (out, [(c["kind"], c.get("key")) for c in staff_changes(real)])
    assert out["copy_id"] == real.copy_id and real.api.scratch.keys() == []


def test_a_pen_edit_of_a_critical_field_in_a_phone_photo_is_a_critical_change(real: Real) -> None:
    """The exit criterion: print, pen edit, phone photo. The public page gives the fixed message; a Court Clerk
    member of the case sees the correct field."""
    box, field = field_box(real, "fir_number")
    ocr = real.api.client.get(f"/ocr-jobs/{real.job}/result", headers=real.api.as_user(*IO)).json()
    page_w = next(p["width"] for p in ocr["pages"] if p["page"] == field["page"])
    img = render(real.pdf, real.scale)
    k = img.shape[1] / page_w  # the OCR page and this drawing have different sizes: scale the box
    edited = pen_edit(img, [v * k for v in box], "0999/2031")
    out = public_check(real, photos(real.pdf, real.scale, {0: edited}))
    assert out["outcome"] == "critical_change" and out["message"] == "A critical field was changed.", out
    changes = staff_changes(real)
    assert "fir_number" in [c["key"] for c in changes], changes
    assert "fir_number" not in json.dumps(out) and real.api.scratch.keys() == []


def test_the_qr_copied_onto_a_tampered_dataset_document_is_a_critical_change(real: Real) -> None:
    """Replay: a valid QR of the sealed FIR printed on the same FIR with its date of report changed by the dataset
    tampering tool. The QR is good; the content is not."""
    stamped = qr.stamp_pdf(dataset_pdf(TAMPERED_VERSION), "application/pdf",
                           qr.read_qr_texts(qr.images_from_upload(real.pdf, "application/pdf")[0])[0],
                           real.copy_id, "2026-11-27")
    out = public_check(real, photos(stamped, real.scale))
    assert out["outcome"] == "critical_change", out
    assert any(c["key"] == "date_of_report" for c in staff_changes(real))
