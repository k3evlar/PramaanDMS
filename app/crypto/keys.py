"""Key services: wrap and unwrap data keys with the key-encryption key (KEK), rotate it, and read
the app's named secrets (Phase 18).

Key hierarchy (docs/KEY_MANAGEMENT.md):
- OpenBao's own master key protects everything OpenBao stores (unsealed at start).
- The KEK `pramaan-kek` is a Transit key inside OpenBao. It never leaves OpenBao: the app sends a
  data key to be wrapped or unwrapped, and gets the result back.
- Each stored file has its own random 256-bit data key (DEK), kept only in wrapped form.
- Named secrets (field HMAC key, record signing key, sign-in secret) live in OpenBao's KV store.

`OpenBaoKeyService` talks to OpenBao over its HTTP API (httpx, already a dependency). `LocalKeyService`
has the same interface for tests; it is never used by the stack. Nothing here implements a cipher:
AES-256-GCM comes from the `cryptography` library and Transit.
"""

from __future__ import annotations

import base64
import json
import os
import re
from typing import Any, Protocol

from ..evidence.storage import StorageError

KEK_NAME = "pramaan-kek"
SEAL_KEY_NAME = "pramaan-seal"  # Transit ed25519 key that signs intake seals (Phase 19)
LEDGER_KEY_NAME = "pramaan-ledger"  # Transit ed25519 key that signs transparency log entries and tree heads (Phase 20)
CHECKPOINT_PATH = "ledger_checkpoint"  # KV v2 name of the ledger checkpoint (the worker writes it)
_VERSION_RE = re.compile(r"^[a-z]+:v(\d+):")


class KeyError_(StorageError):
    """The key service refused or could not be reached. Fail closed: nothing is stored or read."""


def wrapped_version(wrapped: str) -> int:
    m = _VERSION_RE.match(wrapped)
    if not m:
        raise KeyError_("wrapped key has no version prefix")
    return int(m.group(1))


class KeyService(Protocol):
    kek_name: str

    def wrap(self, dek: bytes) -> tuple[str, int]: ...
    def unwrap(self, wrapped: str) -> bytes: ...
    def rewrap(self, wrapped: str) -> tuple[str, int]: ...
    def rotate(self) -> int: ...
    def latest_version(self) -> int: ...
    def secret(self, name: str) -> str: ...
    # Phase 19: signing keys. The private key never leaves the key service.
    def sign(self, key_name: str, message: bytes) -> tuple[str, int]: ...
    def sign_batch(self, key_name: str, messages: list[bytes]) -> tuple[list[str], int]: ...
    def public_keys(self, key_name: str) -> dict[int, bytes]: ...
    def rotate_key(self, key_name: str) -> int: ...
    def checkpoint_read(self) -> dict[str, Any] | None: ...
    def checkpoint_write(self, data: dict[str, Any]) -> None: ...


class LocalKeyService:
    """Test stand-in: KEK versions in memory, the same behaviour as Transit (old versions still
    unwrap, new wraps use the latest). Never used by the stack."""

    def __init__(self, secrets: dict[str, str] | None = None) -> None:
        self.kek_name = KEK_NAME
        self._versions: dict[int, bytes] = {1: os.urandom(32)}
        self._secrets = dict(secrets or {})
        self.min_decryption_version = 1
        self._signing: dict[str, dict[int, Any]] = {}
        self._checkpoint: dict[str, Any] | None = None

    def _sign_versions(self, key_name: str) -> dict[int, Any]:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        return self._signing.setdefault(key_name, {1: Ed25519PrivateKey.generate()})

    def sign(self, key_name: str, message: bytes) -> tuple[str, int]:
        versions = self._sign_versions(key_name)
        v = max(versions)
        return base64.b64encode(versions[v].sign(message)).decode(), v

    def sign_batch(self, key_name: str, messages: list[bytes]) -> tuple[list[str], int]:
        versions = self._sign_versions(key_name)
        v = max(versions)
        return [base64.b64encode(versions[v].sign(m)).decode() for m in messages], v

    def public_keys(self, key_name: str) -> dict[int, bytes]:
        from cryptography.hazmat.primitives import serialization

        return {v: k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
                for v, k in self._sign_versions(key_name).items()}

    def rotate_key(self, key_name: str) -> int:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        versions = self._sign_versions(key_name)
        v = max(versions) + 1
        versions[v] = Ed25519PrivateKey.generate()
        return v

    def checkpoint_read(self) -> dict[str, Any] | None:
        return dict(self._checkpoint) if self._checkpoint is not None else None

    def checkpoint_write(self, data: dict[str, Any]) -> None:
        self._checkpoint = dict(data)

    def _aes(self, v: int):  # type: ignore[no-untyped-def]
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        return AESGCM(self._versions[v])

    def wrap(self, dek: bytes) -> tuple[str, int]:
        v = self.latest_version()
        nonce = os.urandom(12)
        ct = self._aes(v).encrypt(nonce, dek, self.kek_name.encode())
        return f"local:v{v}:" + base64.b64encode(nonce + ct).decode(), v

    def unwrap(self, wrapped: str) -> bytes:
        v = wrapped_version(wrapped)
        if v < self.min_decryption_version or v not in self._versions:
            raise KeyError_("key version is not available for decryption")
        raw = base64.b64decode(wrapped.split(":", 2)[2])
        try:
            return self._aes(v).decrypt(raw[:12], raw[12:], self.kek_name.encode())
        except Exception as e:  # noqa: BLE001 - any failure means the wrapped key is not ours
            raise KeyError_("wrapped key does not open") from e

    def rewrap(self, wrapped: str) -> tuple[str, int]:
        return self.wrap(self.unwrap(wrapped))

    def rotate(self) -> int:
        v = self.latest_version() + 1
        self._versions[v] = os.urandom(32)
        return v

    def latest_version(self) -> int:
        return max(self._versions)

    def secret(self, name: str) -> str:
        if name not in self._secrets:
            raise KeyError_(f"secret {name} not found")
        return self._secrets[name]


class OpenBaoKeyService:
    """Transit (KEK) and KV v2 (named secrets) through OpenBao's HTTP API."""

    def __init__(self, addr: str, token: str, *, kek_name: str = KEK_NAME, transit: str = "transit",
                 kv: str = "pramaan-kv", timeout: float = 5.0, client=None) -> None:  # type: ignore[no-untyped-def]
        import httpx

        self.kek_name = kek_name
        self._transit, self._kv = transit, kv
        self._http = client or httpx.Client(base_url=addr.rstrip("/"), timeout=timeout,
                                            headers={"X-Vault-Token": token})

    def _call(self, method: str, path: str, json: dict | None = None) -> dict:  # type: ignore[type-arg]
        import httpx

        try:
            r = self._http.request(method, f"/v1/{path}", json=json)
        except httpx.HTTPError as e:
            raise KeyError_("key service unreachable") from e
        if r.status_code >= 400:
            # Status only: OpenBao error bodies can echo request details.
            raise KeyError_(f"key service refused the request ({r.status_code})")
        return r.json() if r.content else {}

    def wrap(self, dek: bytes) -> tuple[str, int]:
        out = self._call("POST", f"{self._transit}/encrypt/{self.kek_name}",
                         {"plaintext": base64.b64encode(dek).decode()})
        ct = out["data"]["ciphertext"]
        return ct, wrapped_version(ct)

    def unwrap(self, wrapped: str) -> bytes:
        out = self._call("POST", f"{self._transit}/decrypt/{self.kek_name}", {"ciphertext": wrapped})
        return base64.b64decode(out["data"]["plaintext"])

    def rewrap(self, wrapped: str) -> tuple[str, int]:
        # Transit re-encrypts under the latest KEK version without returning the data key.
        out = self._call("POST", f"{self._transit}/rewrap/{self.kek_name}", {"ciphertext": wrapped})
        ct = out["data"]["ciphertext"]
        return ct, wrapped_version(ct)

    def rotate(self) -> int:
        self._call("POST", f"{self._transit}/keys/{self.kek_name}/rotate")
        return self.latest_version()

    def latest_version(self) -> int:
        out = self._call("GET", f"{self._transit}/keys/{self.kek_name}")
        return int(out["data"]["latest_version"])

    def secret(self, name: str) -> str:
        out = self._call("GET", f"{self._kv}/data/{name}")
        return str(out["data"]["data"]["value"])

    # -- signing keys (Phase 19) -------------------------------------------------------------
    def sign(self, key_name: str, message: bytes) -> tuple[str, int]:
        """Ed25519 signature by the latest version of a Transit signing key: (base64, version)."""
        out = self._call("POST", f"{self._transit}/sign/{key_name}",
                         {"input": base64.b64encode(message).decode()})
        m = re.match(r"^vault:v(\d+):(.+)$", out["data"]["signature"])
        if not m:
            raise KeyError_("the key service returned a signature in an unknown format")
        return m.group(2), int(m.group(1))

    def sign_batch(self, key_name: str, messages: list[bytes]) -> tuple[list[str], int]:
        """Many Ed25519 signatures in one Transit call (batch input): ([base64], version)."""
        if not messages:
            return [], self.latest_key_version(key_name)
        out = self._call("POST", f"{self._transit}/sign/{key_name}",
                         {"batch_input": [{"input": base64.b64encode(m).decode()} for m in messages]})
        results = out["data"].get("batch_results") or []
        if len(results) != len(messages):
            raise KeyError_("the key service returned the wrong number of signatures")
        sigs: list[str] = []
        versions: set[int] = set()
        for r in results:
            m = re.match(r"^vault:v(\d+):(.+)$", r.get("signature") or "")
            if not m:
                raise KeyError_("the key service returned a signature in an unknown format")
            sigs.append(m.group(2))
            versions.add(int(m.group(1)))
        if len(versions) != 1:
            raise KeyError_("the key service signed one batch with different key versions")
        return sigs, versions.pop()

    def latest_key_version(self, key_name: str) -> int:
        return int(self._call("GET", f"{self._transit}/keys/{key_name}")["data"]["latest_version"])

    def public_keys(self, key_name: str) -> dict[int, bytes]:
        """Raw 32-byte public key of every version of a signing key."""
        out = self._call("GET", f"{self._transit}/keys/{key_name}")
        keys = out["data"]["keys"]
        try:
            return {int(v): base64.b64decode(k["public_key"]) for v, k in keys.items()}
        except (KeyError, TypeError, ValueError) as e:
            raise KeyError_("the key service returned public keys in an unknown format") from e

    # -- ledger checkpoint (M4 review fix): only the worker token may write it ------------------
    def checkpoint_read(self) -> dict[str, Any] | None:
        """The ledger checkpoint kept in KV, or None if none was written yet (404)."""
        import httpx

        try:
            r = self._http.request("GET", f"/v1/{self._kv}/data/{CHECKPOINT_PATH}")
        except httpx.HTTPError as e:
            raise KeyError_("key service unreachable") from e
        if r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise KeyError_(f"key service refused the request ({r.status_code})")
        try:
            value = json.loads(r.json()["data"]["data"]["value"])
        except (KeyError, TypeError, ValueError):
            return {}  # present but unreadable: the guard reports it
        return value if isinstance(value, dict) else {}

    def checkpoint_write(self, data: dict[str, Any]) -> None:
        self._call("POST", f"{self._kv}/data/{CHECKPOINT_PATH}", {"data": {"value": json.dumps(data, sort_keys=True)}})

    def rotate_key(self, key_name: str) -> int:
        self._call("POST", f"{self._transit}/keys/{key_name}/rotate")
        out = self._call("GET", f"{self._transit}/keys/{key_name}")
        return int(out["data"]["latest_version"])
