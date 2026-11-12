"""Legal Hash runtime (Phase 15): the service refuses a swapped model, reports missing models as
"could not verify", and signs fingerprint records v2."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.legalhash import registry as R
from app.legalhash.runtime import check_fingerprint_v2, compare, fingerprint_v2, load_runtime

KEY = b"k" * 32


def test_a_swapped_model_file_is_refused_when_the_service_loads(tmp_path: Path) -> None:
    reg = R.load()
    folder = tmp_path / reg.model("narrative_hash")["folder"]
    folder.mkdir(parents=True)
    for name in reg.expected("narrative_hash"):
        (folder / name).write_bytes(b"not the registered file")
    load_runtime.cache_clear()
    with pytest.raises(R.RegistryError, match="does not match the signed registry"):
        load_runtime(str(tmp_path))
    load_runtime.cache_clear()


def test_missing_models_are_reported_not_hidden(tmp_path: Path) -> None:
    load_runtime.cache_clear()
    rt = load_runtime(str(tmp_path))  # an empty folder: no model files at all
    assert rt.narrative is None and rt.tagger is None
    assert sorted(rt.missing) == ["field_tagger", "narrative_hash"]
    assert rt.versions()["models_missing"] == ["narrative_hash", "field_tagger"]
    page = np.full((1170, 827, 3), 255, np.uint8)
    for i in range(20):
        cv2.putText(page, f"Line {i} of the page with some words {i * 7}", (40, 60 + 45 * i),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
    ocr = {"pages": [{"page": 1, "width": 827, "height": 1170, "words": []}]}
    out, summary = compare(rt, f_changes=[], f_unsure=[], original_ocr=ocr, candidate_ocr=ocr,
                           original_map={"fields": []}, key=KEY, doc_type="FIR", original_images=[page],
                           candidate_images=[page.copy()], photo=False)
    assert out.verdict == "Inconclusive"  # never Equivalent with the narrative unchecked
    assert out.could_not_verify[0]["kind"] == "narrative_unreadable"
    assert "not available" in out.could_not_verify[0]["detail"]
    assert summary["narrative"] == {"read": False, "model": "missing"} and summary["visual"]["aligned"] == 1
    load_runtime.cache_clear()


def test_fingerprint_v2_is_signed_and_an_edit_breaks_it() -> None:
    page = np.full((1170, 827, 3), 255, np.uint8)
    cv2.circle(page, (400, 900), 70, (90, 40, 160), 3, cv2.LINE_AA)
    f = {"fields": [{"field": "district", "fp": "ab" * 32}], "entities": [], "key_id": "k1", "extractor_version": "1",
         "rules_version": "1", "fingerprint_version": "1"}
    signed = fingerprint_v2(None, document_version_id="v1", sha256="0" * 64, page_count=1, f_record=f,
                            ocr={"pages": []}, key=KEY, doc_type="FIR", images=[page], secret="s" * 40)
    assert signed["algorithm"] == "Ed25519" and check_fingerprint_v2(signed)
    assert signed["record"]["N"] is None  # no narrative model: stated, not faked
    assert signed["record"]["V"] and signed["record"]["V"][0]["kind"] == "stamp"
    edited = json.loads(json.dumps(signed))
    edited["record"]["F"]["fields"][0]["fp"] = "cd" * 32
    assert not check_fingerprint_v2(edited)
    other = fingerprint_v2(None, document_version_id="v1", sha256="0" * 64, page_count=1, f_record=f,
                           ocr={"pages": []}, key=KEY, doc_type="FIR", images=[page], secret="t" * 40)
    assert other["public_key"] != signed["public_key"]  # the key comes from the worker's secret
