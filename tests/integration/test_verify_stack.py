"""Verify on the running stack (Phase 8): nginx, API, Valkey, the worker with the real OCR engine
and field key, PostgreSQL and SeaweedFS. It leaves one test case, one locked original and two
locked candidate files in the dev stack.
"""

from __future__ import annotations

import io
import time

import httpx
import pytest
from PIL import Image, ImageDraw, ImageFont

HEADERS = {"X-Pramaan-User": "it.verifier", "X-Pramaan-Role": "IO"}


@pytest.fixture(scope="module")
def base(dotenv: dict[str, str]) -> str:
    return f"https://127.0.0.1:{dotenv.get('PRAMAAN_HTTPS_PORT', '8443')}/api"


def page_png(fir: str = "142/2026", noise: int = 0) -> bytes:
    im = Image.new("RGB", (1240, 900), "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=40)
    d.text((80, 60), "FIRST INFORMATION REPORT", fill="black", font=font)
    d.text((80, 160), f"3. FIR No.: {fir}", fill="black", font=font)
    d.text((80, 260), "Date of report: 12.03.2026", fill="black", font=font)
    if noise:
        d.point([(5 + noise, 5)], fill="black")  # a different file with the same text
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def wait(http: httpx.Client, path: str) -> dict:
    deadline = time.time() + 180
    while time.time() < deadline:
        body = http.get(path).json()
        if body["status"] not in ("queued", "running"):
            return body
        time.sleep(1)
    raise AssertionError(f"timed out: {body}")


def test_verify_end_to_end_on_the_stack(base: str) -> None:
    with httpx.Client(base_url=base, headers=HEADERS, timeout=30) as http:
        case = http.post("/cases", json={"title": "Integration test (verify)"}).json()
        up = http.post(f"/cases/{case['id']}/documents", data={"doc_type": "FIR", "title": "Verify test"},
                       files={"file": ("page.png", page_png(), "image/png")})
        assert up.status_code == 201, up.text
        doc = up.json()["document_id"]
        job = http.post(f"/documents/{doc}/versions/1/ocr").json()
        assert wait(http, f"/ocr-jobs/{job['job_id']}")["status"] == "done"

        same = http.post(f"/documents/{doc}/versions/1/verify", files={"files": ("same.png", page_png(), "image/png")})
        assert same.status_code == 201 and same.json()["verdict"]["verdict"] == "Identical", same.text

        sent = http.post(f"/documents/{doc}/versions/1/verify",
                         files={"files": ("copy.png", page_png("143/2026"), "image/png")})
        assert sent.status_code == 202, sent.text
        vid = sent.json()["verification_id"]
        out = wait(http, f"/verifications/{vid}")
        v = out["verdict"]
        assert out["status"] == "done" and v is not None, out
        assert (v["verdict"], v["severity"]) == ("Tampered", "Major"), v["record"]
        assert [c["key"] for c in v["record"]["changes"]] == ["fir_number"]
        assert v["record"]["changes"][0]["candidate"][0]["page"] == 1
        assert v["record"]["versions"]["ocr_engine"] == "ppocrv5_mobile"

        r = http.post(f"/verifications/{vid}/rerun")
        assert r.status_code == 202, r.text
        deadline = time.time() + 180
        while time.time() < deadline and not http.get(f"/verifications/{vid}").json()["reruns"]:
            time.sleep(1)
        [again] = http.get(f"/verifications/{vid}").json()["reruns"]
        assert again["matches_first"] is True, again["differs_in"]
        assert [x["verification_id"] for x in http.get(f"/documents/{doc}/verifications").json()] == [vid, same.json()["verification_id"]]
        vals = http.get(f"/verifications/{vid}/values").json()  # Phase 9 change view
        assert vals["available"] is True and vals["changes"][0]["original"][0].endswith("142/2026"), vals
        assert vals["changes"][0]["candidate"][0].endswith("143/2026"), vals
        page = http.get(f"/verifications/{vid}/pages/1")
        assert page.status_code == 200 and page.headers["content-type"] == "image/png"
        assert page.headers["x-pramaan-orientation"] == "1"  # nginx passes the header through


def test_a_sideways_phone_photo_is_shown_upright_and_its_change_is_found(base: str) -> None:
    """Phase 9: a photo stored landscape with EXIF orientation 6 (as phones save them)."""
    with httpx.Client(base_url=base, headers=HEADERS, timeout=30) as http:
        case = http.post("/cases", json={"title": "Integration test (phone photo)"}).json()
        up = http.post(f"/cases/{case['id']}/documents", data={"doc_type": "FIR", "title": "Photo test"},
                       files={"file": ("page.png", page_png(), "image/png")})
        doc = up.json()["document_id"]
        job = http.post(f"/documents/{doc}/versions/1/ocr").json()
        assert wait(http, f"/ocr-jobs/{job['job_id']}")["status"] == "done"

        upright = Image.open(io.BytesIO(page_png("143/2026"))).convert("RGB")
        stored = upright.transpose(Image.Transpose.ROTATE_90)  # what the sensor saved; EXIF 6 turns it back
        exif = stored.getexif()
        exif[0x0112] = 6
        buf = io.BytesIO()
        stored.save(buf, "JPEG", quality=95, exif=exif.tobytes())
        sent = http.post(f"/documents/{doc}/versions/1/verify", files={"files": ("IMG_0001.jpg", buf.getvalue(), "image/jpeg")})
        assert sent.status_code == 202, sent.text
        vid = sent.json()["verification_id"]
        v = wait(http, f"/verifications/{vid}")["verdict"]
        assert (v["verdict"], [c["key"] for c in v["record"]["changes"]]) == ("Tampered", ["fir_number"]), v["record"]
        assert v["record"]["candidate"]["pages"][0]["width"] == stored.width  # boxes stay in stored pixels

        page = http.get(f"/verifications/{vid}/pages/1")
        assert page.headers["x-pramaan-orientation"] == "6"
        assert Image.open(io.BytesIO(page.content)).size == upright.size  # shown upright
