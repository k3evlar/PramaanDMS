"""Signed model registry and verdict config (Phase 15, LEGAL_HASH_SPEC.md section 11).

`app/legalhash/model_registry.json` names every model file the Legal Hash may load, by SHA-256,
and holds the verdict config (thresholds and rule versions). It is signed with an Ed25519 key
kept off the repository (`ml/registry`); the worker has only the public key
(`registry_public_key.txt`). The worker:

- refuses a registry whose signature does not check (so an edited threshold is refused),
- refuses a model file whose SHA-256 is not the one the registry names (a swapped model),
and reports which part failed. Nothing in the registry is secret.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REGISTRY_FILE = HERE / "model_registry.json"
SIGNATURE_FILE = HERE / "model_registry.sig"
PUBLIC_KEY_FILE = HERE / "registry_public_key.txt"


class RegistryError(RuntimeError):
    """The registry, its signature or a model file does not check; nothing is loaded."""


def canonical(obj: Any) -> bytes:
    """The bytes that are signed: sorted keys, no spaces, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def public_key_from_text(text: str) -> Any:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    return Ed25519PublicKey.from_public_bytes(base64.b64decode(text.strip()))


@dataclass(frozen=True)
class Registry:
    data: dict[str, Any]

    @property
    def config(self) -> dict[str, Any]:
        return self.data["config"]

    @property
    def version(self) -> str:
        return str(self.data["registry_version"])

    def model(self, name: str) -> dict[str, Any]:
        try:
            return self.data["models"][name]
        except KeyError:
            raise RegistryError(f"model {name!r} is not in the signed registry") from None

    def expected(self, name: str) -> dict[str, str]:
        """File name -> SHA-256 of every file of a model."""
        return dict(self.model(name)["files"])

    def check_model_files(self, name: str, folder: Path) -> dict[str, str]:
        """Every file of the model must exist in `folder` with the registered SHA-256."""
        want = self.expected(name)
        for fname, sha in want.items():
            p = folder / fname
            if not p.is_file():
                raise RegistryError(f"model {name!r}: file {fname} is missing")
            if sha256_file(p) != sha:
                raise RegistryError(f"model {name!r}: {fname} does not match the signed registry")
        return want


def load(registry_file: Path = REGISTRY_FILE, signature_file: Path = SIGNATURE_FILE,
         public_key_file: Path = PUBLIC_KEY_FILE) -> Registry:
    """The registry, after checking its Ed25519 signature with the public key."""
    from cryptography.exceptions import InvalidSignature

    try:
        data = json.loads(registry_file.read_text(encoding="utf-8"))
        sig = base64.b64decode(signature_file.read_text(encoding="utf-8").strip())
        key = public_key_from_text(public_key_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise RegistryError(f"registry files cannot be read ({type(e).__name__})") from None
    try:
        key.verify(sig, canonical(data))
    except InvalidSignature:
        raise RegistryError("the model registry or its config was changed: signature does not check") from None
    return Registry(data)
