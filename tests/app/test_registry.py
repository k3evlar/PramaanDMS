"""Signed model registry (Phase 15): a swapped model and an edited config are both blocked."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from app.legalhash import registry as R


def make(tmp: Path, files: dict[str, bytes]) -> tuple[Path, Path, Path, Path]:
    """A model folder, a registry naming its files, a signature and a public key, all temporary."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    folder = tmp / "model"
    folder.mkdir()
    for name, data in files.items():
        (folder / name).write_bytes(data)
    reg = {"registry_version": "t", "models": {"narrative_hash": {"folder": "model", "files": {
        n: R.sha256_file(folder / n) for n in files}}}, "config": {"n": {"t_n": 0.05}, "f": {"min_conf": 0.7}}}
    key = Ed25519PrivateKey.generate()
    reg_file, sig_file, pub_file = tmp / "registry.json", tmp / "registry.sig", tmp / "public.txt"
    reg_file.write_text(json.dumps(reg), encoding="utf-8")
    sig_file.write_text(base64.b64encode(key.sign(R.canonical(reg))).decode(), encoding="utf-8")
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    pub_file.write_text(base64.b64encode(pub).decode(), encoding="utf-8")
    return folder, reg_file, sig_file, pub_file


FILES = {"narrative_hash.onnx": b"model weights", "vocab.txt": b"[PAD]\n[UNK]\n"}


def test_a_signed_registry_loads_and_its_models_check(tmp_path: Path) -> None:
    folder, reg, sig, pub = make(tmp_path, FILES)
    r = R.load(reg, sig, pub)
    assert r.config["n"]["t_n"] == 0.05
    assert r.check_model_files("narrative_hash", folder) == r.expected("narrative_hash")


def test_an_edited_threshold_is_refused(tmp_path: Path) -> None:
    _, reg, sig, pub = make(tmp_path, FILES)
    data = json.loads(reg.read_text(encoding="utf-8"))
    data["config"]["n"]["t_n"] = 0.5  # someone loosens the narrative threshold
    reg.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(R.RegistryError, match="signature does not check"):
        R.load(reg, sig, pub)


def test_an_edited_model_hash_is_refused(tmp_path: Path) -> None:
    _, reg, sig, pub = make(tmp_path, FILES)
    data = json.loads(reg.read_text(encoding="utf-8"))
    data["models"]["narrative_hash"]["files"]["narrative_hash.onnx"] = "0" * 64
    reg.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(R.RegistryError):
        R.load(reg, sig, pub)


def test_a_swapped_model_file_is_refused(tmp_path: Path) -> None:
    folder, reg, sig, pub = make(tmp_path, FILES)
    (folder / "narrative_hash.onnx").write_bytes(b"other weights")  # the registry itself is untouched
    with pytest.raises(R.RegistryError, match="does not match the signed registry"):
        R.load(reg, sig, pub).check_model_files("narrative_hash", folder)


def test_a_missing_model_file_or_unknown_model_is_refused(tmp_path: Path) -> None:
    folder, reg, sig, pub = make(tmp_path, FILES)
    (folder / "vocab.txt").unlink()
    r = R.load(reg, sig, pub)
    with pytest.raises(R.RegistryError, match="missing"):
        r.check_model_files("narrative_hash", folder)
    with pytest.raises(R.RegistryError, match="not in the signed registry"):
        r.expected("field_tagger")


def test_a_registry_signed_by_another_key_is_refused(tmp_path: Path) -> None:
    _, reg, sig, _ = make(tmp_path, FILES)
    other = tmp_path / "other"
    other.mkdir()
    _, _, _, other_pub = make(other, FILES)
    with pytest.raises(R.RegistryError):
        R.load(reg, sig, other_pub)


def test_the_committed_registry_is_signed() -> None:
    r = R.load()  # app/legalhash/model_registry.json, .sig and registry_public_key.txt
    assert set(r.data["models"]) == {"narrative_hash", "field_tagger"}
    assert r.config["f"]["min_conf"] == 0.7 and r.config["n"]["t_n"] == 0.05078125


def test_the_committed_registry_matches_the_model_files_when_present() -> None:
    root = Path(__file__).resolve().parents[2] / "data" / "models"
    r = R.load()
    for name, m in r.data["models"].items():
        folder = root / m["folder"]
        if not folder.exists():
            pytest.skip("model files not present (data/models is not in git)")
        r.check_model_files(name, folder)
