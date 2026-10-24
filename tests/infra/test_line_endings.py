"""Files run inside Linux containers must keep LF line endings in every checkout.

Regression (D101): a Windows clone (core.autocrlf=true) checked out
docker/postgres/init/01-roles.sh with CRLF; postgres failed with "/bin/sh^M: bad
interpreter" and never created the database roles, so `migrate` could not log in.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTAINER_FILES = ["docker/postgres/init/01-roles.sh", "docker/api.Dockerfile", "frontend/Dockerfile",
                   "frontend/nginx.conf", "docker-compose.yml"]


@pytest.mark.parametrize("rel", CONTAINER_FILES)
def test_gitattributes_forces_lf(rel: str) -> None:
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    out = subprocess.run(["git", "check-attr", "eol", "--", rel], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    assert out.strip().endswith("eol: lf"), out


def test_shell_scripts_have_no_crlf() -> None:
    scripts = [p for p in ROOT.rglob("*.sh") if not any(part.startswith(".") or part == "node_modules"
                                                        for part in p.relative_to(ROOT).parts)]
    assert scripts, "expected at least one shell script"
    for p in scripts:
        assert b"\r\n" not in p.read_bytes(), f"{p.relative_to(ROOT)} has CRLF line endings"
