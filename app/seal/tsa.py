"""RFC 3161 request and reply handling (Phase 19).

The back end has no internet (D73), so the default time-stamp authority is a local test TSA
container (docker/tsa/server.py). It is NOT a trusted authority and is labelled so everywhere.
`PRAMAAN_TSA_URL` can point at a public TSA instead (docker/compose.freetsa.yml).

`request_token` sends a query for the SHA-256 of the canonical seal record and returns the token
(the CMS TimeStampToken inside the reply). It does not trust the reply: the caller verifies it
against the TSA certificate (verify.py) before storing it.
"""

from __future__ import annotations

import os
from typing import Any

from asn1crypto import cms, core, tsp

LOCAL_LABEL = "local test TSA, not a trusted authority"


class _Resp(core.Sequence):
    """A TimeStampResp whose token is optional, so that a refusal (status only) can be read."""

    _fields = [("status", tsp.PKIStatusInfo), ("time_stamp_token", cms.ContentInfo, {"optional": True})]


class TsaError(Exception):
    """The TSA did not give a token. The message is short and holds no secret or content."""


def build_query(record_sha256_hex: str, nonce: int | None = None) -> tuple[bytes, int]:
    nonce = int.from_bytes(os.urandom(8), "big") if nonce is None else nonce
    req = tsp.TimeStampReq({
        "version": "v1",
        "message_imprint": {"hash_algorithm": {"algorithm": "sha256"}, "hashed_message": bytes.fromhex(record_sha256_hex)},
        "nonce": nonce,
        "cert_req": True,
    })
    return req.dump(), nonce


def token_from_reply(reply: bytes, nonce: int | None = None) -> bytes:
    """The TimeStampToken (DER) from a TimeStampResp; refuses a reply with a bad status or nonce."""
    try:
        resp = _Resp.load(reply)
        status = resp["status"]["status"].native
        if status not in ("granted", "granted_with_mods"):
            raise TsaError(f"the TSA refused the request ({status})")
        info = resp["time_stamp_token"]
        token: bytes = info.dump()
        if nonce is not None:
            tst = info["content"]["encap_content_info"]["content"].parsed
            if tst["nonce"].native != nonce:
                raise TsaError("the TSA reply has a different nonce")
        return token
    except TsaError:
        raise
    except Exception as e:  # noqa: BLE001
        raise TsaError("the TSA reply could not be read") from e


def request_token(url: str, record_sha256_hex: str, *, timeout: float = 10.0, client: Any = None) -> bytes:
    """Ask the configured TSA (never a URL from a user) for a token. Redirects are not followed
    (ASVS V15.3.2): a redirect answer is a failure."""
    import httpx

    query, nonce = build_query(record_sha256_hex)
    http = client or httpx.Client(timeout=timeout, follow_redirects=False)
    try:
        r = http.post(url, content=query, headers={"Content-Type": "application/timestamp-query"})
    except httpx.HTTPError as e:
        raise TsaError("the TSA could not be reached") from e
    finally:
        if client is None:
            http.close()
    if r.status_code != 200:
        raise TsaError(f"the TSA answered {r.status_code}")
    return token_from_reply(r.content, nonce)
