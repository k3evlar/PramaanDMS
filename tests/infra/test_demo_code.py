"""tools/demo_code.py: the current code for a demo account, from seed-demo's output format."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pyotp
import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "demo_code.py"
SECRET = "AAAABBBBCCCCDDDD"  # test-only, low entropy
SAMPLE = f"""
USR-IO-4491 (IO, Insp. K. Rao)
  password:     aaaa-bbbb-cccc-1111
  TOTP secret:  {SECRET}
  backup codes: abcde-fghjk
"""


def _tool():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("demo_code", TOOL)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def test_prints_the_current_code_for_the_user(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _tool()
    fixed = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(pyotp.TOTP, "now", lambda self: self.at(fixed))
    assert mod.code_for("USR-IO-4491", SAMPLE) == pyotp.TOTP(SECRET).at(fixed)


def test_unknown_user_names_the_users_there() -> None:
    with pytest.raises(SystemExit, match="USR-IO-4491"):
        _tool().code_for("USR-NOBODY-1", SAMPLE)
