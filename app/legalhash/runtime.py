"""The full Legal Hash in the worker (Phase 15): signed registry, models, and one comparison.

`load_runtime(model_dir)` checks the signed registry (refuses an edited config), then each model
file against its registered SHA-256 (refuses a swapped model). A model folder that is missing is
not an error: that part then reports "could not verify" (a fresh clone without the model files
still runs, honestly). `compare` runs F (fields, with the tagger when the config says so), N
(narrative hash and checks) and V (stamps and signatures) and combines them (verdict.py).

`fingerprint_v2` builds the signed fingerprint record of an original (LEGAL_HASH_SPEC.md section
10): F fingerprints, N window codes, V regions with their hashes, page count and versions,
signed with Ed25519. It holds no document text.
"""

from __future__ import annotations

import base64
import hashlib
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from . import registry as reg_mod
from .fields import extract, pages_from_ocr
from .narrative import load_lexicon, narrative_view, windows
from .verdict import VERDICT_LOGIC_VERSION, Combined, combine, narrative_changes, visual_unsure
from .visual import VISUAL_VERSION, Thresholds, change_items, decide_page, ink_mask, measure_page, phash, regions, to_work

log = logging.getLogger("pramaan.legalhash")
FINGERPRINT_V2 = "2"


@dataclass
class Runtime:
    registry: reg_mod.Registry
    narrative: Any = None  # NarrativeModel or None (not available)
    tagger: Any = None  # FieldTagger or None
    lexicon: frozenset[str] = frozenset()
    missing: list[str] = field(default_factory=list)

    @property
    def config(self) -> dict[str, Any]:
        return self.registry.config

    def versions(self) -> dict[str, Any]:
        models = {name: m["files"] for name, m in self.registry.data["models"].items() if name not in self.missing}
        return {"registry": self.registry.version, "verdict_logic": VERDICT_LOGIC_VERSION, "visual": VISUAL_VERSION,
                "models": {k: v.get(next(f for f in v if f.endswith(".onnx"))) for k, v in models.items()},
                "models_missing": list(self.missing)}


@lru_cache(maxsize=4)
def load_runtime(model_dir: str) -> Runtime:
    """Raises registry.RegistryError for a bad signature or a swapped model file."""
    from .narrative_model import NarrativeModel
    from .tagger import FieldTagger

    reg = reg_mod.load()
    rt = Runtime(reg)
    root = Path(model_dir)
    for name in ("narrative_hash", "field_tagger"):
        folder = root / reg.model(name)["folder"]
        if not folder.is_dir():
            rt.missing.append(name)
            log.warning("legal hash model not available", extra={"model": name})
            continue
        want = reg.check_model_files(name, folder)
        if name == "narrative_hash":
            rt.narrative = NarrativeModel.load(folder, expected=want)
            rt.lexicon = load_lexicon(folder / "vocab.txt")
        else:
            rt.tagger = FieldTagger.load(folder, expected=want)
    return rt


def _tagger_args(rt: Runtime) -> tuple[Any, dict[str, Any] | None]:
    f = rt.config["f"]
    if f.get("tagger") and rt.tagger is not None:
        return rt.tagger, {"min_prob": f["tagger_min_prob"], "conf_mode": f["tagger_conf_mode"]}
    return None, None


def field_maps(rt: Runtime, original_ocr: dict[str, Any], candidate_ocr: dict[str, Any], key: bytes,
               doc_type: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Both field maps made the same way (with the tagger when the config says so)."""
    tg, settings = _tagger_args(rt)
    return (extract(pages_from_ocr(original_ocr), key, doc_type, tg, settings),
            extract(pages_from_ocr(candidate_ocr), key, doc_type, tg, settings))


def _field_boxes(fmap: dict[str, Any]) -> dict[int, list[list[float]]]:
    out: dict[int, list[list[float]]] = {}
    for f in fmap["fields"]:
        for b in f["boxes"]:
            out.setdefault(int(b[0]), []).append([float(x) for x in b[1:]])
    return out


def compare(rt: Runtime, *, f_changes: list[dict[str, Any]], f_unsure: list[dict[str, Any]],
            original_ocr: dict[str, Any], candidate_ocr: dict[str, Any], original_map: dict[str, Any],
            key: bytes, doc_type: str | None, original_images: list[np.ndarray],
            candidate_images: list[np.ndarray], photo: bool) -> tuple[Combined, dict[str, Any]]:
    """N and V on top of F's result, combined. Returns the verdict and a summary for the record."""
    cfg = rt.config
    summary: dict[str, Any] = {}
    if rt.narrative is not None:
        a = narrative_view(pages_from_ocr(original_ocr), key, doc_type)
        b = narrative_view(pages_from_ocr(candidate_ocr), key, doc_type)
        n_ch, n_un, summary["narrative"] = narrative_changes(a, b, rt.narrative.bits, cfg["n"]["t_n"], rt.lexicon)
    else:
        n_ch, n_un = [], [{"kind": "narrative_unreadable", "key": "narrative", "major": False,
                           "detail": "narrative wording not checked: the narrative model is not available",
                           "original": [], "candidate": []}]
        summary["narrative"] = {"read": False, "model": "missing"}
    v = cfg["v"]
    th = Thresholds(v["t_v"], v["removed_frac"], v["t_o"], v["t_r"], v["stamp_added_min"], v["mark_added_min"])
    results = [decide_page(measure_page(o, c, i + 1), th)
               for i, (o, c) in enumerate(zip(original_images, candidate_images, strict=False))]
    o_px = {p["page"]: (p["width"], p["height"]) for p in original_ocr["pages"]}
    c_px = {p["page"]: (p["width"], p["height"]) for p in candidate_ocr["pages"]}
    v_ch = change_items(results, o_px, c_px, _field_boxes(original_map))
    v_un = visual_unsure(results)
    summary["visual"] = {"pages": len(results), "aligned": sum(r.aligned for r in results),
                         "marks_checked": all(r.marks_checked for r in results)}
    out = combine(f_changes, f_unsure, n_changes=n_ch, n_unsure=n_un, v_changes=v_ch, v_unsure=v_un, photo=photo,
                  v_photo_mode=v["photo_mode"])
    return out, summary


# Fingerprint record v2 (signed)

def signing_key(secret: str) -> Any:
    """The Ed25519 key for fingerprint records, derived from the worker's secret (setup_env.py).
    Moves to OpenBao in Phase 18."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("pramaan-record-v2:" + secret).encode()).digest())


def public_key_text(key: Any) -> str:
    from cryptography.hazmat.primitives import serialization

    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def fingerprint_v2(rt: Runtime | None, *, document_version_id: str, sha256: str, page_count: int,
                   f_record: dict[str, Any], ocr: dict[str, Any], key: bytes, doc_type: str | None,
                   images: list[np.ndarray], secret: str) -> dict[str, Any]:
    """The signed fingerprint record of an original. N is None when the model is not available."""
    n_part = None
    if rt is not None and rt.narrative is not None:
        view = narrative_view(pages_from_ocr(ocr), key, doc_type)
        if view is not None:
            ws = windows(view)
            codes = rt.narrative.bits([w.text for w in ws]) if ws else []
            n_part = {"windows": [{"sentences": list(w.sentences), "bits": format(int(b, 2), "064x") if b else ""}
                                  for w, b in zip(ws, codes, strict=True)],
                      "model_sha256": rt.versions()["models"].get("narrative_hash")}
    v_part = []
    for i, img in enumerate(images):
        w = to_work(img)
        m = ink_mask(w)
        hh, ww = m.shape
        for r in regions(m):
            x0, y0, x1, y1 = r.box
            v_part.append({"page": i + 1, "kind": r.kind, "box": [round(x0 / ww, 4), round(y0 / hh, 4),
                                                                  round(x1 / ww, 4), round(y1 / hh, 4)],
                           "phash": format(phash(m[y0:y1, x0:x1]), "016x")})
    body = {"version": FINGERPRINT_V2, "document_version_id": document_version_id, "sha256": sha256,
            "page_count": page_count, "F": {k: f_record[k] for k in ("fields", "entities", "key_id", "extractor_version",
                                                                     "rules_version", "fingerprint_version")},
            "N": n_part, "V": v_part, "versions": rt.versions() if rt is not None else {}}
    return sign_record(body, secret)


def sign_record(body: dict[str, Any], secret: str) -> dict[str, Any]:
    """Wrap a fingerprint record body with its Ed25519 signature (Phase 19: used for every kind)."""
    k = signing_key(secret)
    return {"record": body, "signature": base64.b64encode(k.sign(reg_mod.canonical(body))).decode(),
            "public_key": public_key_text(k), "algorithm": "Ed25519"}


def check_fingerprint_v2(signed: dict[str, Any]) -> bool:
    from cryptography.exceptions import InvalidSignature

    try:
        reg_mod.public_key_from_text(signed["public_key"]).verify(base64.b64decode(signed["signature"]),
                                                                  reg_mod.canonical(signed["record"]))
        return True
    except (InvalidSignature, KeyError, ValueError):
        return False


__all__ = ["Runtime", "load_runtime", "field_maps", "compare", "fingerprint_v2", "check_fingerprint_v2"]
