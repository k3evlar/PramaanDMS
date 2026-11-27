"""app/crypto/bootstrap.py against a small fake OpenBao: first run, second run, a lost token, safety
checks. The real server was also run by hand (PROGRESS.md, Phase 18)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.crypto import bootstrap

REAL_BAO = bootstrap.Bao


class FakeBao:
    def __init__(self, audit_on: bool = True) -> None:
        self.initialized = False
        self.sealed = True
        self.mounts: set[str] = set()
        self.keys: set[str] = set()
        self.kv: dict[str, str] = {}
        self.policies: dict[str, str] = {}
        self.tokens: dict[str, list[str]] = {}
        self.audit_on = audit_on
        self.calls: list[str] = []
        self.root = "root-t0ken"

    def handler(self, req: httpx.Request) -> httpx.Response:
        path, m = req.url.path.removeprefix("/v1/"), req.method
        body = json.loads(req.content or b"{}")
        self.calls.append(f"{m} {path}")
        authed = req.headers.get("X-Vault-Token") == self.root
        if path == "sys/health":
            return httpx.Response(200 if (self.initialized and not self.sealed) or req.url.params else 503, json={})
        if path == "sys/init":
            if m == "GET":
                return httpx.Response(200, json={"initialized": self.initialized})
            self.initialized = True
            return httpx.Response(200, json={"keys_base64": ["unseal-key"], "root_token": self.root})
        if path == "sys/seal-status":
            return httpx.Response(200, json={"sealed": self.sealed})
        if path == "sys/unseal":
            self.sealed = body["key"] != "unseal-key"
            return httpx.Response(200, json={"sealed": self.sealed})
        if not authed:
            return httpx.Response(403, json={"errors": ["permission denied"]})
        if path == "sys/audit":
            return httpx.Response(200, json={"data": {"file/": {}} if self.audit_on else {}})
        if path == "sys/mounts":
            return httpx.Response(200, json={"data": {f"{x}/": {} for x in self.mounts}})
        if path.startswith("sys/mounts/"):
            self.mounts.add(path.removeprefix("sys/mounts/"))
            return httpx.Response(204)
        if path == "pramaan-kv/config":
            return httpx.Response(200 if "pramaan-kv" in self.mounts else 400, json={})
        if path.startswith("transit/keys/"):
            name = path.removeprefix("transit/keys/")
            if m == "GET":
                return httpx.Response(200 if name in self.keys else 404, json={})
            self.keys.add(name)
            return httpx.Response(204)
        if path.startswith("pramaan-kv/data/"):
            name = path.removeprefix("pramaan-kv/data/")
            if m == "GET":
                return httpx.Response(200, json={}) if name in self.kv else httpx.Response(404, json={})
            self.kv[name] = body["data"]["value"]
            return httpx.Response(200, json={})
        if path.startswith("sys/policies/acl/"):
            self.policies[path.removeprefix("sys/policies/acl/")] = body["policy"]
            return httpx.Response(204)
        if path == "auth/token/create":
            tok = f"tok-{len(self.tokens)}"
            self.tokens[tok] = body["policies"]
            return httpx.Response(200, json={"auth": {"client_token": tok}})
        if path == "auth/token/lookup":
            pol = self.tokens.get(body["token"])
            return httpx.Response(200, json={"data": {"policies": pol}}) if pol else httpx.Response(403, json={})
        if path == "auth/token/renew":
            return httpx.Response(200, json={})
        return httpx.Response(404, json={})


def run(fake: FakeBao, folder: Path, monkeypatch: pytest.MonkeyPatch) -> int:
    client = httpx.Client(base_url="http://bao:8200", transport=httpx.MockTransport(fake.handler))
    monkeypatch.setattr(bootstrap, "DIR", folder)
    monkeypatch.setattr(bootstrap, "Bao", lambda addr: REAL_BAO(addr, client))
    monkeypatch.setattr(bootstrap.time, "sleep", lambda s: None)
    return bootstrap.main()


def test_first_run_sets_everything_up_and_a_second_run_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                       capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeBao()
    assert run(fake, tmp_path, monkeypatch) == 0
    assert (tmp_path / "bootstrap/unseal.key").read_text() == "unseal-key"
    assert (tmp_path / "bootstrap/root.token").read_text() == fake.root
    assert fake.keys == {"pramaan-kek", "pramaan-seal", "pramaan-ledger"} and set(fake.kv) == {"auth_secret", "field_hmac", "record_signing"}
    assert all(len(v) >= 40 for v in fake.kv.values())
    api_tok, worker_tok = (tmp_path / "api/token").read_text(), (tmp_path / "worker/token").read_text()
    assert fake.tokens[api_tok] == ["pramaan-api"] and fake.tokens[worker_tok] == ["pramaan-worker"]
    # least privilege in the policies
    assert "rotate" in fake.policies["pramaan-api"] and "rotate" not in fake.policies["pramaan-worker"]
    assert "auth_secret" in fake.policies["pramaan-api"] and "field_hmac" not in fake.policies["pramaan-api"]
    assert "field_hmac" in fake.policies["pramaan-worker"] and "auth_secret" not in fake.policies["pramaan-worker"]
    # Phase 19: only the API signs with and rotates the seal key; the worker has no access to it
    assert "transit/sign/pramaan-seal" in fake.policies["pramaan-api"]
    worker = fake.policies["pramaan-worker"]
    # D188: the worker may read the seal key's public keys (to check a QR) but never sign or rotate with it
    assert "transit/sign/pramaan-seal" not in worker and "transit/keys/pramaan-seal/rotate" not in worker
    assert 'path "transit/keys/pramaan-seal" { capabilities = ["read"] }' in worker
    # Phase 20: only the worker signs with the log key; the API reads its public keys and rotates it
    assert "transit/sign/pramaan-ledger" in fake.policies["pramaan-worker"]
    assert "transit/sign/pramaan-ledger" not in fake.policies["pramaan-api"]
    assert "transit/keys/pramaan-ledger/rotate" in fake.policies["pramaan-api"]
    assert "transit/keys/pramaan-ledger/rotate" not in fake.policies["pramaan-worker"]
    assert "pramaan-ledger" in fake.keys
    out = capsys.readouterr().out
    for secret in [fake.root, "unseal-key", api_tok, *fake.kv.values()]:
        assert secret not in out  # nothing secret printed
    secrets_before, keys_before = dict(fake.kv), set(fake.keys)
    fake.sealed = True  # a restart: sealed again
    assert run(fake, tmp_path, monkeypatch) == 0
    assert not fake.sealed and fake.kv == secrets_before and fake.keys == keys_before
    assert (tmp_path / "api/token").read_text() == api_tok  # kept and renewed, not reissued
    assert fake.calls.count("POST auth/token/renew") == 2


def test_a_lost_or_wrong_token_is_reissued(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeBao()
    run(fake, tmp_path, monkeypatch)
    (tmp_path / "worker/token").write_text("not-a-token")
    assert run(fake, tmp_path, monkeypatch) == 0
    assert fake.tokens[(tmp_path / "worker/token").read_text()] == ["pramaan-worker"]


def test_stops_when_the_audit_log_is_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bootstrap, "_eventually", lambda check, seconds=30, every=1.0: check())
    assert run(FakeBao(audit_on=False), tmp_path, monkeypatch) == 1


def test_stops_when_initialised_but_the_unseal_key_is_gone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeBao()
    run(fake, tmp_path, monkeypatch)
    (tmp_path / "bootstrap/unseal.key").unlink()
    fake.sealed = True
    assert run(fake, tmp_path, monkeypatch) == 1


def test_an_unwritable_folder_stops_before_initialising(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review finding 6: the unseal key is shown once; never initialise if it cannot be kept."""
    fake = FakeBao()

    def no_write(path, text):  # type: ignore[no-untyped-def]
        raise PermissionError("read-only")

    monkeypatch.setattr(bootstrap, "_write_private", no_write)
    assert run(fake, tmp_path, monkeypatch) == 1
    assert fake.initialized is False


def test_service_tokens_have_no_default_policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[dict] = []  # type: ignore[type-arg]
    fake = FakeBao()
    original = fake.handler

    def spy(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/auth/token/create":
            created.append(json.loads(req.content))
        return original(req)

    fake.handler = spy  # type: ignore[method-assign]
    assert run(fake, tmp_path, monkeypatch) == 0
    assert len(created) == 2 and all(c["no_default_policy"] is True for c in created)
