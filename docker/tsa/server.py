"""LOCAL TEST time-stamp authority for the demo. It is NOT a trusted authority (Phase 19, D64).

A tiny HTTP server that answers RFC 3161 requests (`application/timestamp-query`) by calling
`openssl ts -reply`. OpenSSL does all the cryptography; this file only moves bytes. The key and
certificate are made by tools/setup_env.py and mounted read-only. Python standard library only.

    POST /        body: a DER TimeStampReq    answer: a DER TimeStampResp
    GET  /health  answer: ok
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KEY_DIR = Path(os.environ.get("TSA_KEY_DIR", "/run/tsa"))
WORK = Path(os.environ.get("TSA_WORK_DIR", "/tmp/tsa"))
PORT = int(os.environ.get("TSA_PORT", "3161"))
OPENSSL = os.environ.get("TSA_OPENSSL", "openssl")  # tests point it at the program they found
MAX_QUERY = 4096
LOCK = threading.Lock()  # openssl updates the serial file, so one reply at a time

CONFIG = """
[ tsa ]
default_tsa = tsa_config1
[ tsa_config1 ]
serial = {work}/serial
crypto_device = builtin
signer_cert = {keys}/tsa.pem
certs = {keys}/chain.pem
signer_key = {keys}/tsa.key
signer_digest = sha256
default_policy = 1.2.3.4.1
digests = sha256, sha384, sha512
accuracy = secs:1
ordering = no
tsa_name = no
ess_cert_id_chain = no
ess_cert_id_alg = sha256
"""


def setup() -> Path:
    WORK.mkdir(parents=True, exist_ok=True)
    serial = WORK / "serial"
    if not serial.exists():  # a fresh random start, so a restart never repeats a serial number
        serial.write_text(os.urandom(8).hex().upper().lstrip("0") + "\n")
    cnf = WORK / "openssl.cnf"
    cnf.write_text(CONFIG.format(work=WORK.as_posix(), keys=KEY_DIR.as_posix()))  # forward slashes: openssl reads backslashes as escapes
    return cnf


def reply(query: bytes, cnf: Path) -> bytes:
    with LOCK, tempfile.TemporaryDirectory(dir=WORK) as d:
        q, out = Path(d, "q.tsq"), Path(d, "r.tsr")
        q.write_bytes(query)
        subprocess.run([OPENSSL, "ts", "-reply", "-config", str(cnf), "-section", "tsa_config1",
                        "-queryfile", str(q), "-out", str(out)], check=True, capture_output=True, timeout=10)
        return out.read_bytes()


class Handler(BaseHTTPRequestHandler):
    cnf: Path

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, b"ok", "text/plain")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        n = int(self.headers.get("Content-Length", "0") or 0)
        if self.headers.get("Content-Type", "") != "application/timestamp-query" or not 0 < n <= MAX_QUERY:
            self._send(400, b"bad request", "text/plain")
            return
        try:
            body = reply(self.rfile.read(n), self.cnf)
        except (subprocess.SubprocessError, OSError):
            self._send(400, b"the request was refused", "text/plain")  # no detail: nothing to leak
            return
        self._send(200, body, "application/timestamp-reply")

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - quiet, no request content
        print("tsa:", format % args, flush=True)


def main() -> None:
    Handler.cnf = setup()
    print("local test TSA (not a trusted authority) listening", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()  # noqa: S104 - internal network only


if __name__ == "__main__":
    main()
