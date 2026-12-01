"""Owner's last-resort recovery: remove a person's two-step login (authenticator apps).

Use when someone (for example the only admin) lost every authenticator and no other admin can
reset it from the Users page. Run from the owner's computer with the Firebase service account
and the production DATABASE_URL (for the audit log):

    python -m app.reset_mfa --email owner@example.com

The person then signs in with their password and must enrol an authenticator again before
using the admin console. The command asks for confirmation unless --yes is given, and writes
an audit-log entry (action user.mfa_reset, source cli).
"""
import argparse
import logging
import sys
from collections.abc import Callable

from sqlalchemy import func, select

from .core import audit
from .core.identity_toolkit import IdentityToolkitClient, IdentityToolkitError
from .database import SessionLocal
from .models import User
from .services.users import accounts


def run(
    email: str,
    *,
    yes: bool,
    client: IdentityToolkitClient,
    lookup_uid: Callable[[str], str | None],
    session_factory=SessionLocal,
    ask: Callable[[str], str] = input,
    revoke: Callable[[str], None] | None = None,
) -> int:
    email = email.strip().lower()
    try:
        uid = lookup_uid(email)
    except Exception as exc:
        print(f"error: couldn't look up {email} in Firebase ({exc.__class__.__name__}); check the service account",
              file=sys.stderr)
        return 1
    if uid is None:
        print(f"error: no Firebase login exists for {email}", file=sys.stderr)
        return 1
    try:
        factors = client.list_user_factors(uid)
    except IdentityToolkitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not factors:
        print(f"{email} has no two-step login enrolled; nothing to reset.")
        return 0
    names = ", ".join(f.display_name or f.kind for f in factors)
    print(f"{email} has {len(factors)} second factor(s): {names}")
    if not yes and ask("Remove all of them? Type 'reset' to confirm: ").strip().lower() != "reset":
        print("Cancelled; nothing changed.")
        return 1
    try:
        removed = client.reset_user_mfa(uid)
    except IdentityToolkitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if revoke is not None:
        try:
            revoke(uid)
        except Exception as exc:  # the reset itself succeeded
            print(f"warning: couldn't sign the person out everywhere ({exc.__class__.__name__})", file=sys.stderr)
    with session_factory() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        audit.record(db, actor_id=None, action="user.mfa_reset", entity_type="user",
                     entity_id=user.id if user else uid,
                     details={"email": email, "factors_removed": removed, "source": "cli"})
        db.commit()
    print(f"Removed {removed} second factor(s) for {email}. They must enrol an authenticator at next sign-in.")
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Remove a person's two-step login (owner's last resort)")
    parser.add_argument("--email", required=True)
    parser.add_argument("--yes", action="store_true", help="Don't ask for confirmation")
    args = parser.parse_args(argv)
    try:
        client = IdentityToolkitClient.from_settings()
    except IdentityToolkitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return run(args.email, yes=args.yes, client=client, lookup_uid=accounts.get_uid_by_email,
               revoke=accounts.revoke_sessions)


if __name__ == "__main__":
    raise SystemExit(main())
