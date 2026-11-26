"""OCR as a background job on the running stack (Phase 6 step 5).

Upload through nginx, ask for OCR, and let the real Celery worker run the real engine on
PostgreSQL and SeaweedFS. It leaves one test case, one locked original and one cleaned image
in the dev stack.
"""

from __future__ import annotations

import io
import time

import httpx
import pytest
from PIL import Image, ImageDraw, ImageFont

HEADERS = {"X-Pramaan-User": "it.officer", "X-Pramaan-Role": "IO"}


@pytest.fixture(scope="module")
def base(dotenv: dict[str, str]) -> str:
    return f"https://127.0.0.1:{dotenv.get('PRAMAAN_HTTPS_PORT', '8443')}/api"


def page_png() -> bytes:
    im = Image.new("RGB", (1240, 900), "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=40)
    d.text((80, 120), "FIR No.: 142/2026 dated 12.03.2026", fill="black", font=font)
    d.text((80, 260), "Property value Rs 45,000/-", fill="black", font=font)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_ocr_job_runs_in_the_worker_and_stores_words_boxes_and_the_cleaned_image(
        base: str, dotenv: dict[str, str], s3_admin) -> None:  # type: ignore[no-untyped-def]
    with httpx.Client(base_url=base, headers=HEADERS, timeout=30) as http:
        case = http.post("/cases", json={"title": "Integration test (OCR)"}).json()
        up = http.post(f"/cases/{case['id']}/documents", data={"doc_type": "FIR", "title": "OCR test"},
                       files={"file": ("page.png", page_png(), "image/png")})
        assert up.status_code == 201, up.text
        doc = up.json()["document_id"]

        t = time.perf_counter()
        r = http.post(f"/documents/{doc}/versions/1/ocr")
        assert r.status_code == 202 and time.perf_counter() - t < 2.0  # the API only queues
        job = r.json()
        assert job["status"] in ("queued", "running", "done") and job["engine"] == "ppocrv5_mobile"
        assert http.post(f"/documents/{doc}/versions/1/ocr").json()["job_id"] == job["job_id"]  # idempotent

        deadline = time.time() + 180
        while time.time() < deadline:
            st = http.get(f"/ocr-jobs/{job['job_id']}").json()
            if st["status"] not in ("queued", "running"):
                break
            time.sleep(1)
        assert st["status"] == "done", st
        res = http.get(f"/ocr-jobs/{job['job_id']}/result").json()
        # Phase 7: the worker made the field map right after OCR, with the worker-only key.
        assert st["result"]["field_map"] is not None, st
        fields = http.get(f"/ocr-jobs/{job['job_id']}/fields").json()
        assert fields["key_id"].startswith("hk1:") and fields["doc_type"] == "FIR"
        fir = next(f for f in fields["fields"] if f["field"] == "fir_number")
        assert len(fir["fp"]) == 64 and fir["page"] == 1
        # Endpoints the web UI uses (frontend integration, D110).
        assert [m["user_id"] for m in http.get(f"/cases/{case['id']}/members").json()] == ["it.officer"]
        assert [j["job_id"] for j in http.get(f"/documents/{doc}/ocr-jobs").json()] == [job["job_id"]]
        preview = http.get(f"/documents/{doc}/versions/1/pages/1")
        assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")

    words = res["pages"][0]["words"]
    text = " ".join(w["text"] for w in words)
    assert "142/2026" in text and "12.03.2026" in text, text
    assert all(0 <= w["conf"] <= 1 and w["w"] > 0 and w["h"] > 0 and len(w["quad"]) == 4 for w in words)
    assert res["engine"]["name"] == "ppocrv5_mobile" and res["engine"]["config"]["max_side_len"] == 2000

    derived = dotenv.get("PRAMAAN_DERIVED_BUCKET", "pramaan-derived")
    key = res["pages"][0]["cleaned_image_key"]
    obj = s3_admin.get_object(Bucket=derived, Key=key)
    assert obj["Body"].read().startswith(b"\x89PNG")
    assert "ObjectLockMode" not in obj  # derived files are rebuildable, so they are not locked


def test_nginx_serves_the_web_app(base: str) -> None:
    root = base.removesuffix("/api")
    with httpx.Client(timeout=30) as http:
        page = http.get(f"{root}/cases")  # a client-side route: nginx answers with the app shell
        assert page.status_code == 200 and "<title>Pramaan DMS</title>" in page.text
        assert http.get(f"{root}/api/health/live").json()["status"] == "ok"
