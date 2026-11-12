"""Make and sign the model registry (Phase 15). Run by the model owner, not by the service.

    python -m ml.registry.sign keygen                 # once: data/keys/registry_signing_key.txt (git-ignored)
                                                      #       and app/legalhash/registry_public_key.txt
    python -m ml.registry.sign build                  # write app/legalhash/model_registry.json from the
                                                      #       model folders and ml/registry/config.json
    python -m ml.registry.sign sign                   # sign it: app/legalhash/model_registry.sig

The private key never enters the repository or an image. The worker checks the signature with the
public key and every model file against its SHA-256 (app/legalhash/registry.py).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path

from app.legalhash.registry import (PUBLIC_KEY_FILE, REGISTRY_FILE, SIGNATURE_FILE, canonical, load,
                                    sha256_file)

ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = ROOT / "data" / "keys" / "registry_signing_key.txt"
CONFIG = Path(__file__).resolve().parent / "config.json"
MODELS = {
    "narrative_hash": {"folder": "narrative_hash/muril_v1", "files": ["narrative_hash.onnx", "vocab.txt", "export.json"],
                       "card": "docs/MODEL_CARD.md section 1"},
    "field_tagger": {"folder": "field_tagger/muril_v1", "files": ["field_tagger.onnx", "vocab.txt", "export.json"],
                     "card": "docs/MODEL_CARD.md section 2"},
}
MODEL_ROOT = ROOT / "data" / "models"


def keygen(key_file: Path = KEY_FILE, public_file: Path = PUBLIC_KEY_FILE) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if key_file.exists():
        raise SystemExit(f"{key_file} exists; a new key would make the signed registry invalid")
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(base64.b64encode(raw).decode() + "\n", encoding="utf-8")
    if os.name != "nt":
        key_file.chmod(0o600)
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    public_file.write_text(base64.b64encode(pub).decode() + "\n", encoding="utf-8")


def build(model_root: Path = MODEL_ROOT, config: Path = CONFIG, out: Path = REGISTRY_FILE) -> dict:
    cfg = json.loads(config.read_text(encoding="utf-8"))
    models = {}
    for name, m in MODELS.items():
        folder = model_root / m["folder"]
        files = {f: sha256_file(folder / f) for f in m["files"]}
        export = json.loads((folder / "export.json").read_text(encoding="utf-8"))
        models[name] = {"folder": m["folder"], "files": files, "card": m["card"],
                        "encoder": export.get("encoder", {}).get("repo", "google/muril-base-cased")}
    data = {"registry_version": cfg.pop("registry_version"), "models": models, "config": cfg}
    out.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return data


def sign(key_file: Path = KEY_FILE, registry: Path = REGISTRY_FILE, signature: Path = SIGNATURE_FILE) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key_file.read_text(encoding="utf-8").strip()))
    data = json.loads(registry.read_text(encoding="utf-8"))
    signature.write_text(base64.b64encode(key.sign(canonical(data))).decode() + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("keygen", "build", "sign", "check"))
    a = ap.parse_args(argv)
    if a.cmd == "keygen":
        keygen()
    elif a.cmd == "build":
        build()
    elif a.cmd == "sign":
        sign()
    reg = load() if a.cmd in ("sign", "check") else None
    if reg is not None:
        for name, m in reg.data["models"].items():
            reg.check_model_files(name, MODEL_ROOT / m["folder"])
        print(json.dumps({"registry_version": reg.version, "models": sorted(reg.data["models"]), "signature": "ok",
                          "model_files": "ok"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
