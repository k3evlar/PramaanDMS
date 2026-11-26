"""Virus scan and quarantine before intake (Phase 22, ASVS V5.4.3, threat T25).

Every uploaded original and every verify copy is streamed to ClamAV (clamd INSTREAM over TCP) after the
type and size checks and before anything is stored. The scan is a second line: the first is the strict
type check and the limits in `filetypes.py`.

- Clean: the upload goes on.
- Infected: refused with 422 `virus_found`. The file is kept, encrypted, in the separate quarantine bucket
  (never mixed with evidence) and an `upload.quarantined` custody event records the signature name, the
  SHA-256 and the size. The event holds no content.
- Scanner not reachable: refused with 503 `scanner_unavailable` (fail closed). `PRAMAAN_CLAMAV_REQUIRED=false`
  relaxes this for tests: the upload then goes on with a warning in the log.

The scanner never receives the file name. The EICAR test string is never written to a file in this
project; tests build it in memory.
"""

from __future__ import annotations

import logging
import socket
import struct
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, BinaryIO, Protocol

from ..access.identity import Actor
from ..custody.events import record
from ..errors import ApiError
from .storage import ObjectStore, StorageError

log = logging.getLogger("pramaan.scan")
CHUNK = 64 * 1024


class ScannerUnavailable(RuntimeError):
    """clamd did not answer, or answered with an error. Details go to the server log only."""


class Scanner(Protocol):
    def scan(self, fp: BinaryIO) -> str | None:
        """Return the signature name when infected, None when clean. Raises ScannerUnavailable."""


class ClamdScanner:
    def __init__(self, host: str, port: int, timeout: float = 30.0) -> None:
        self.host, self.port, self.timeout = host, port, timeout

    def scan(self, fp: BinaryIO) -> str | None:
        fp.seek(0)
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(b"zINSTREAM\0")
                while chunk := fp.read(CHUNK):
                    sock.sendall(struct.pack(">I", len(chunk)) + chunk)
                sock.sendall(struct.pack(">I", 0))
                reply = b""
                while not reply.endswith(b"\0") and len(reply) < 4096:
                    part = sock.recv(1024)
                    if not part:
                        break
                    reply += part
        except (OSError, struct.error) as e:
            raise ScannerUnavailable(type(e).__name__) from None
        finally:
            fp.seek(0)
        return parse_reply(reply)


def parse_reply(reply: bytes) -> str | None:
    text = reply.rstrip(b"\0\n").decode("ascii", errors="replace")
    if text.endswith(" OK"):
        return None
    if text.endswith(" FOUND"):
        name = text[:-len(" FOUND")].split(": ", 1)[-1].strip()
        return "".join(c for c in name if c.isalnum() or c in "._-+/")[:80] or "unknown"
    raise ScannerUnavailable("scanner error reply")  # "... ERROR", a size limit, or an empty reply


class Quarantine:
    """Scans a file and, when it is infected, keeps it and refuses it. One per app (`app.state.quarantine`)."""

    def __init__(self, scanner: Scanner, store: ObjectStore | None, retention_days: int, required: bool = True) -> None:
        self.scanner, self.store, self.retention_days, self.required = scanner, store, retention_days, required

    def check(self, fp: BinaryIO, *, sha256: str, size: int, md5_b64: str, media_type: str, source: str,
              actor: Actor, sf: Any, case_id: uuid.UUID | None, document_id: uuid.UUID | None,
              client_ip: str | None) -> None:
        """Raise ApiError when the file must not be accepted; return when it is clean."""
        try:
            signature = self.scanner.scan(fp)
        except ScannerUnavailable as e:
            log.error("virus scanner not available", extra={"reason": str(e), "required": self.required})
            if self.required:
                raise ApiError(503, "scanner_unavailable",
                               "The virus scanner is not available, so the file was not accepted. Try again later.") from None
            log.warning("scan skipped: PRAMAAN_CLAMAV_REQUIRED is off")
            return
        if signature is None:
            return
        key = f"quarantine/{uuid.uuid4()}/{sha256}"
        details: dict[str, Any] = {"signature": signature, "sha256": sha256, "size_bytes": size, "source": source}
        if self.store is not None:
            try:
                retain = datetime.now(timezone.utc) + timedelta(days=self.retention_days)
                stored = self.store.put_original(key, fp, size=size, sha256=sha256, md5_b64=md5_b64,
                                                 media_type="application/octet-stream", retain_until=retain)
                details.update({"bucket": stored.bucket, "object_key": stored.key})
            except StorageError:
                log.exception("could not store the quarantined file", extra={"sha256": sha256})
                details["stored"] = False
        try:
            with sf() as s, s.begin():
                record(s, "upload.quarantined", actor, case_id=case_id, document_id=document_id,
                       client_ip=client_ip, details=details)
        except Exception:  # noqa: BLE001 - the refusal itself must still reach the caller
            log.exception("could not record upload.quarantined", extra={"sha256": sha256})
        log.warning("file refused by the virus scanner", extra={"signature": signature, "sha256": sha256})
        raise ApiError(422, "virus_found", f"The file was refused: the virus scanner found {signature}. "
                       "It was kept apart for review and not stored with the evidence.")


class CleanScanner:
    """Test stand-in: every file is clean."""

    def scan(self, fp: BinaryIO) -> str | None:
        return None


def build_quarantine(settings: Any, store: ObjectStore | None, scanner: Scanner | None = None) -> Quarantine:
    sc = scanner or ClamdScanner(settings.clamav_host, settings.clamav_port, settings.clamav_timeout_seconds)
    return Quarantine(sc, store, settings.quarantine_retention_days, settings.clamav_required)


__all__ = ["ClamdScanner", "Quarantine", "CleanScanner", "ScannerUnavailable", "build_quarantine", "parse_reply"]
