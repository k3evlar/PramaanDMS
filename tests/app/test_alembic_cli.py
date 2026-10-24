"""The `alembic` command must find the app package the way the migrate container runs it.

Regression: the migrate container failed with "No module named 'app'" because the `alembic`
console script does not put the working directory on sys.path. `prepend_sys_path = .` in
alembic.ini fixes that. Running `python -m alembic` would hide the bug, so this test runs
the console script itself.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _alembic_script() -> str:
    scripts = Path(sys.executable).parent
    for name in ("alembic.exe", "alembic"):
        if (scripts / name).is_file():
            return str(scripts / name)
    found = shutil.which("alembic")
    if not found:
        pytest.skip("alembic console script not found next to the interpreter or on PATH")
    return found


def test_alembic_console_script_imports_the_app() -> None:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    # Offline mode (--sql) runs env.py without connecting, so any URL with the right dialect works.
    env["PRAMAAN_MIGRATION_DATABASE_URL"] = "postgresql+psycopg://owner:test@localhost:5432/pramaan"
    proc = subprocess.run([_alembic_script(), "upgrade", "head", "--sql"], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert "No module named 'app'" not in proc.stderr
    assert "CREATE TABLE" in proc.stdout
