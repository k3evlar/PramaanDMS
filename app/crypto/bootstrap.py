"""OpenBao start-up job (Phase 18): initialise once, unseal at every start, configure, issue tokens.

Runs as the one-shot `openbao-init` service before the API and the worker start:

    python -m app.crypto.bootstrap

Every step is idempotent, so it runs on every `docker compose up`:
1. First run: initialise OpenBao (1 unseal key, 1 root token) and keep both in the git-ignored
   bootstrap folder. Later runs: unseal with the kept key.
2. Enable the Transit engine with the KEK `pramaan-kek` (AES-256-GCM, not exportable) and the seal
   signing keys `pramaan-seal` (Phase 19) and `pramaan-ledger` (Phase 20) (Ed25519, not exportable), a KV v2 store
   `pramaan-kv` with the named secrets (generated here; they are not in .env), and a file audit
   device (declared in docker/openbao/pramaan.hcl) that logs every request is checked to be on.
3. Write two policies and give the API and the worker each their own periodic token, in a folder only
   that service mounts. The API may wrap, unwrap, re-wrap and rotate, read the sign-in secret, and sign
   with and rotate `pramaan-seal`; the worker may wrap and unwrap, and read the field HMAC and record
   signing keys (it has no access to `pramaan-seal`). Phase 20: the log key `pramaan-ledger` is the other
   way round: only the worker signs with it (the sequencer runs there); the API may read its public keys
   and rotate it (an approved two-person request), and has no right to sign with it. M4 review fix: only the
   worker may create, update and read the KV path `ledger_checkpoint` (the transparency log checkpoint that is
   kept outside the database); the API has no access to it.

Dev and demo only: one unseal key and a kept root token. docs/KEY_MANAGEMENT.md describes the
production path (several unseal key holders or an external auto-unseal, no kept root token).
Nothing secret is printed.
"""

from __future__ import annotations

import os
import secrets
import sys
import time
from pathlib import Path

import httpx

ADDR = os.environ.get("PRAMAAN_OPENBAO_ADDR", "http://openbao:8200").rstrip("/")
DIR = Path(os.environ.get("PRAMAAN_BAO_BOOTSTRAP_DIR", "/run/bao-bootstrap"))
KEK = "pramaan-kek"
SEAL = "pramaan-seal"  # Phase 19: Ed25519 key that signs intake seals
LEDGER = "pramaan-ledger"  # Phase 20: Ed25519 key that signs transparency log entries and tree heads
KV = "pramaan-kv"
SECRETS = ("auth_secret", "field_hmac", "record_signing")
TOKEN_PERIOD = "768h"  # renewed at every start; a token not renewed for 32 days stops working

POLICIES = {
    "pramaan-api": f'''
path "transit/encrypt/{KEK}" {{ capabilities = ["update"] }}
path "transit/decrypt/{KEK}" {{ capabilities = ["update"] }}
path "transit/rewrap/{KEK}" {{ capabilities = ["update"] }}
path "transit/keys/{KEK}/rotate" {{ capabilities = ["update"] }}
path "transit/keys/{KEK}" {{ capabilities = ["read"] }}
path "{KV}/data/auth_secret" {{ capabilities = ["read"] }}
path "transit/sign/{SEAL}" {{ capabilities = ["update"] }}
path "transit/keys/{SEAL}/rotate" {{ capabilities = ["update"] }}
path "transit/keys/{SEAL}" {{ capabilities = ["read"] }}
path "transit/keys/{LEDGER}/rotate" {{ capabilities = ["update"] }}
path "transit/keys/{LEDGER}" {{ capabilities = ["read"] }}
''',
    "pramaan-worker": f'''
path "transit/encrypt/{KEK}" {{ capabilities = ["update"] }}
path "transit/decrypt/{KEK}" {{ capabilities = ["update"] }}
path "transit/keys/{KEK}" {{ capabilities = ["read"] }}
path "{KV}/data/field_hmac" {{ capabilities = ["read"] }}
path "{KV}/data/record_signing" {{ capabilities = ["read"] }}
path "transit/sign/{LEDGER}" {{ capabilities = ["update"] }}
path "transit/keys/{LEDGER}" {{ capabilities = ["read"] }}
path "{KV}/data/ledger_checkpoint" {{ capabilities = ["create", "update", "read"] }}
path "transit/keys/{SEAL}" {{ capabilities = ["read"] }}
''',
}
SERVICES = {"api": "pramaan-api", "worker": "pramaan-worker"}


class BootstrapError(RuntimeError):
    pass


def _write_private(path: Path, text: str) -> None:
    """Write a file readable only by its owner from the moment it exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def check_writable(folder: Path) -> None:
    """Before initialising (which shows the unseal key once), make sure it can be kept (review finding 6)."""
    for sub in ("bootstrap", "api", "worker"):
        probe = folder / sub / ".write-check"
        try:
            _write_private(probe, "ok")
            probe.unlink()
        except OSError as e:
            raise BootstrapError(f"cannot write to {sub}/ in the bootstrap folder ({type(e).__name__}); "
                                 "fix its owner or permissions before the first start") from None


class Bao:
    def __init__(self, addr: str, client: httpx.Client | None = None) -> None:
        self.http = client or httpx.Client(base_url=addr, timeout=10.0)
        self.token: str | None = None

    def call(self, method: str, path: str, json: dict | None = None, ok: tuple[int, ...] = ()) -> httpx.Response:  # type: ignore[type-arg]
        headers = {"X-Vault-Token": self.token} if self.token else {}
        r = self.http.request(method, f"/v1/{path}", json=json, headers=headers)
        if r.status_code >= 400 and r.status_code not in ok:
            raise BootstrapError(f"{method} {path} answered {r.status_code}")
        return r


def wait_until_up(bao: Bao, seconds: float = 90) -> None:
    end = time.monotonic() + seconds
    while True:
        try:
            r = bao.http.get("/v1/sys/health", params={"uninitcode": 200, "sealedcode": 200, "standbycode": 200})
            if r.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() > end:
            raise BootstrapError("OpenBao did not answer")
        time.sleep(2)


def init_and_unseal(bao: Bao, folder: Path) -> str:
    """The root token. Initialises on the first run, unseals on every run."""
    boot = folder / "bootstrap"
    unseal_file, root_file = boot / "unseal.key", boot / "root.token"
    if not bao.call("GET", "sys/init").json()["initialized"]:
        check_writable(folder)
        out = bao.call("PUT", "sys/init", {"secret_shares": 1, "secret_threshold": 1}).json()
        _write_private(unseal_file, out["keys_base64"][0])
        _write_private(root_file, out["root_token"])
        print("openbao: initialised (unseal key and root token kept in the git-ignored bootstrap folder)")
    if not unseal_file.exists() or not root_file.exists():
        raise BootstrapError("OpenBao is initialised but the bootstrap folder has no unseal key or root token")
    if bao.call("GET", "sys/seal-status").json()["sealed"]:
        if bao.call("PUT", "sys/unseal", {"key": unseal_file.read_text(encoding="utf-8").strip()}).json()["sealed"]:
            raise BootstrapError("OpenBao is still sealed after the unseal key was given")
        print("openbao: unsealed")
    return root_file.read_text(encoding="utf-8").strip()


def _data(body: dict) -> dict:  # type: ignore[type-arg]
    return body.get("data", body)  # type: ignore[no-any-return]


def _eventually(check, seconds: float = 30, every: float = 1.0) -> bool:  # type: ignore[no-untyped-def]
    end = time.monotonic() + seconds
    while True:
        if check():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(every)


def configure(bao: Bao) -> None:
    # The audit log is declared in docker/openbao/pramaan.hcl (OpenBao 2.x refuses to enable audit
    # devices through the API); check that it is on, and stop if it is not.
    def audit_on() -> bool:  # just after unsealing, OpenBao answers 500 or 503 for a few seconds
        r = bao.call("GET", "sys/audit", ok=(500, 503))
        return r.status_code == 200 and "file/" in _data(r.json())

    if not _eventually(audit_on):
        raise BootstrapError("the OpenBao audit log is not on: check the audit block in pramaan.hcl")
    mounts = _data(bao.call("GET", "sys/mounts").json())
    if "transit/" not in mounts:
        bao.call("POST", "sys/mounts/transit", {"type": "transit"})
    if f"{KV}/" not in mounts:
        bao.call("POST", f"sys/mounts/{KV}", {"type": "kv", "options": {"version": "2"}})
    if bao.call("GET", f"transit/keys/{KEK}", ok=(404,)).status_code == 404:
        bao.call("POST", f"transit/keys/{KEK}", {"type": "aes256-gcm96", "exportable": False,
                                                 "allow_plaintext_backup": False})
        print(f"openbao: key {KEK} created")
    for signing_key in (SEAL, LEDGER):
        if bao.call("GET", f"transit/keys/{signing_key}", ok=(404,)).status_code == 404:
            bao.call("POST", f"transit/keys/{signing_key}", {"type": "ed25519", "exportable": False,
                                                             "allow_plaintext_backup": False})
            print(f"openbao: key {signing_key} created")
    # A new KV v2 store answers 400 for a few seconds while it finishes setting up.
    if not _eventually(lambda: bao.call("GET", f"{KV}/config", ok=(400,)).status_code == 200):
        raise BootstrapError(f"the {KV} store did not become ready")
    for name in SECRETS:
        if bao.call("GET", f"{KV}/data/{name}", ok=(404,)).status_code == 404:
            bao.call("POST", f"{KV}/data/{name}", {"data": {"value": secrets.token_urlsafe(32)}})
            print(f"openbao: secret {name} created")
    for name, policy in POLICIES.items():
        bao.call("PUT", f"sys/policies/acl/{name}", {"policy": policy})


def issue_tokens(bao: Bao, folder: Path) -> None:
    for service, policy in SERVICES.items():
        path = folder / service / "token"
        if path.exists():
            current = path.read_text(encoding="utf-8").strip()
            look = bao.call("POST", "auth/token/lookup", {"token": current}, ok=(400, 403))
            if look.status_code == 200 and policy in look.json()["data"].get("policies", []):
                bao.call("POST", "auth/token/renew", {"token": current})
                continue
            if look.status_code == 200:  # a valid token with the wrong policy: revoke it before replacing
                bao.call("POST", "auth/token/revoke", {"token": current}, ok=(400, 403))
        out = bao.call("POST", "auth/token/create", {"policies": [policy], "period": TOKEN_PERIOD, "renewable": True,
                                                     "no_parent": True, "no_default_policy": True,
                                                     "display_name": service}).json()
        _write_private(path, out["auth"]["client_token"])
        print(f"openbao: token for {service} issued")


def main() -> int:
    bao = Bao(ADDR)
    try:
        wait_until_up(bao)
        bao.token = init_and_unseal(bao, DIR)
        # After unsealing, integrated storage elects its leader; writes fail until health says active.
        if not _eventually(lambda: bao.http.get("/v1/sys/health").status_code == 200, seconds=60):
            raise BootstrapError("OpenBao did not become active after unsealing")
        configure(bao)
        issue_tokens(bao, DIR)
    except (BootstrapError, httpx.HTTPError, KeyError, ValueError, OSError) as e:
        print(f"openbao bootstrap failed: {e}", file=sys.stderr)
        return 1
    print("openbao: ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
