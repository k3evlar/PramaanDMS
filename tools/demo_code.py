"""Print the current 6-digit sign-in code for a demo account (local testing only).

    python tools/demo_code.py USR-IO-4491

Reads the git-ignored `data/demo_accounts.txt` written by `python -m app.auth.cli seed-demo`. It prints
the code only, never the stored secret or the password. Use it when testing on the laptop without
an authenticator app. For a demo in front of people, use the authenticator app on a phone.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pyotp

ACCOUNTS = Path(__file__).resolve().parents[1] / "data" / "demo_accounts.txt"


def code_for(user: str, text: str) -> str:
    m = re.search(rf"{re.escape(user)} \(.*?\n  password:\s+\S+\n  TOTP secret:\s+(\S+)", text, re.S)
    if m is None:
        raise SystemExit(f"{user} is not in {ACCOUNTS.name}. Users there: "
                         + ", ".join(re.findall(r"^(USR-[A-Z]+-\d+) \(", text, re.M)))
    totp = pyotp.TOTP(m.group(1))
    return totp.now()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    if not ACCOUNTS.exists():
        raise SystemExit("data/demo_accounts.txt not found: run seed-demo first (README).")
    print(code_for(argv[0], ACCOUNTS.read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
