"""Account administration from the command line (Phase 16, narrowed in Phase 17). There is no
self sign-up: an administrator creates each account (D136).

Run inside the API container, so it uses the stack's database and server secret:

    docker compose exec api python -m app.auth.cli create-user USR-IO-5120 "Insp. S. Iyer" IO
        (asks for the password twice; it is never taken from the command line or printed)
    docker compose exec api python -m app.auth.cli unlock USR-IO-5120
    docker compose exec api python -m app.auth.cli disable USR-IO-5120      (and: enable)
    docker compose exec api python -m app.auth.cli end-sessions USR-IO-5120 (or --all)
    docker compose exec api python -m app.auth.cli seed-demo

Phase 17 (two-person rule, D141): this tool cannot do what needs a second person. `create-user`
makes IO, CLERK and AUDITOR accounts; it makes an ADMIN account only while none exists (the first
one, to start). Granting SUPERVISOR or ADMIN and resetting a password or second factor go through
/approvals. The protective commands (unlock, disable, enable, end-sessions) stay here.

`seed-demo` makes the five demo accounts (USR-IO-4491, USR-SHO-1002, USR-CLK-8821, USR-AUD-3004,
and the Admin USR-ADM-0001) with random passwords and the second factor already set up, and prints
each password, TOTP secret and setup QR code once. Store them in a password manager and add each
secret to an authenticator app before a demo. Running it again skips accounts that exist. It is a
demo seeding tool: it makes a Supervisor and an Admin without a second person, so it runs only when
PRAMAAN_ENV is dev or demo.
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .. import models as _all_models  # noqa: F401  registers every table (custody events point at documents)
from ..access.identity import Actor
from ..config import ConfigError, Settings, load_settings
from ..db import get_engine, make_session_factory, utcnow
from . import mfa, service
from .models import BackupCode, User

CLI_ACTOR = Actor("admin-cli", "ADMIN")

# Same people as the web app's demo identities (frontend/src/store/sessionStore.ts).
DEMO_ACCOUNTS = (
    ("USR-IO-4491", "Insp. K. Rao", "IO"),
    ("USR-SHO-1002", "SHO M. Patel", "SUPERVISOR"),
    ("USR-CLK-8821", "A. Mehta", "CLERK"),
    ("USR-AUD-3004", "R. Nair", "AUDITOR"),
    ("USR-ADM-0001", "System Admin (demo)", "ADMIN"),  # Phase 17: asks for two-person actions
)

# Roles create-user may set alone (Phase 17). ADMIN only while there is no Admin yet.
CLI_ROLES = frozenset({"IO", "CLERK", "AUDITOR"})


def _secret(s: Settings) -> str:
    if s.auth_secret_key is None:
        raise ConfigError("the sign-in secret did not load: run this inside the api container after openbao-init (docs/KEY_MANAGEMENT.md)")
    return s.auth_secret_key.get_secret_value()


def _ask_password() -> str:
    first = getpass.getpass("Password: ")
    if getpass.getpass("Password again: ") != first:
        raise ValueError("the two passwords differ")
    return first


def seed_demo(sf: sessionmaker[Session], server_secret: str, out=sys.stdout) -> list[str]:  # type: ignore[no-untyped-def]
    """Create the demo accounts that do not exist yet, enrolled; returns their user names."""
    made = []
    for username, name, role in DEMO_ACCOUNTS:
        with sf() as s:
            if s.scalar(select(User.id).where(User.username == username)) is not None:
                print(f"{username}: exists, left as it is", file=out)
                continue
        password = secrets.token_urlsafe(12)  # 16 characters, about 96 bits
        service.create_user(sf, username, name, role, password, by=CLI_ACTOR, now=utcnow())
        totp_secret = mfa.new_secret()
        codes = mfa.new_backup_codes()
        with sf() as s, s.begin():
            u = s.scalars(select(User).where(User.username == username)).one()
            u.totp_secret_enc, u.mfa_enrolled = mfa.seal_secret(totp_secret, server_secret), True
            for c in codes:
                s.add(BackupCode(user_id=u.id, code_hash=mfa.hash_backup_code(c)))
        uri = mfa.provisioning_uri(totp_secret, username)
        print(f"\n{username} ({role}, {name})\n  password:     {password}\n  TOTP secret:  {totp_secret}\n"
              f"  backup codes: {' '.join(codes)}\n  setup link:   {uri}", file=out)
        try:
            import segno

            segno.make(uri, error="m").terminal(out=out, compact=True)
        except (ImportError, UnicodeEncodeError):
            pass
        made.append(username)
    if made:
        print("\nShown once. Save these in a password manager and add each TOTP secret to an authenticator app.",
              file=out)
    return made


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.auth.cli", description="Pramaan account administration")
    sub = ap.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user", help="create an account (asks for the password)")
    cu.add_argument("username")
    cu.add_argument("display_name")
    cu.add_argument("role", help="IO, CLERK or AUDITOR (ADMIN only for the first Admin)")
    ul = sub.add_parser("unlock", help="clear a lock after too many failed attempts")
    ul.add_argument("username")
    sub.add_parser("seed-demo", help="create the five demo accounts with the second factor set up (dev, demo)")
    for name in ("disable", "enable"):
        sub.add_parser(name, help=f"{name} an account").add_argument("username")
    es = sub.add_parser("end-sessions", help="end the open sessions of one user, or of everyone")
    es.add_argument("username", nargs="?")
    es.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)
    try:
        settings = load_settings()
        sf = make_session_factory(get_engine(settings))
        if args.cmd == "create-user":
            role = args.role.upper()
            if role not in CLI_ROLES:
                with sf() as s:
                    first_admin = role == "ADMIN" and s.scalar(select(User.id).where(User.role == "ADMIN")) is None
                if not first_admin:
                    print("This tool makes IO, CLERK and AUDITOR accounts (and the first ADMIN). Make the account "
                          "with one of those roles, then ask for SUPERVISOR or ADMIN under /approvals: a second "
                          "person must approve it.", file=sys.stderr)
                    return 2
            service.create_user(sf, args.username, args.display_name, role, _ask_password(),
                                by=CLI_ACTOR, now=utcnow())
            print(f"Created {args.username}. The second factor is set up at the first sign-in.")
        elif args.cmd == "unlock":
            if not service.unlock(sf, args.username, by=CLI_ACTOR, now=utcnow()):
                print(f"No user {args.username}.", file=sys.stderr)
                return 1
            print(f"Unlocked {args.username}.")
        elif args.cmd in ("disable", "enable"):
            n = service.set_disabled(sf, args.username, args.cmd == "disable", by=CLI_ACTOR, now=utcnow())
            print(f"{args.cmd.capitalize()}d {args.username}." + (f" Ended {n} session(s)." if n else ""))
        elif args.cmd == "end-sessions":
            if bool(args.username) == bool(args.all):
                print("Give a user name or --all.", file=sys.stderr)
                return 2
            n = service.end_sessions(sf, None if args.all else args.username, by=CLI_ACTOR, now=utcnow())
            print(f"Ended {n} session(s).")
        elif args.cmd == "seed-demo":
            if settings.env not in ("dev", "demo"):
                print("seed-demo runs only when PRAMAAN_ENV is dev or demo.", file=sys.stderr)
                return 1
            seed_demo(sf, _secret(settings))
    except (ValueError, ConfigError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
