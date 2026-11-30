"""Create (or promote) the first admin in a fresh database.

Run once against the production database after the first deploy, for a person
who already has a Firebase login (Firebase console > Authentication > Add user):

    python -m app.create_admin --email owner@example.com --name "Shop Owner"

The command never creates or prints passwords. It looks up the Firebase user by
email (needs the Firebase service account, as the API does) and links the staff
record to it; the admin then signs in at /admin/login and enrols two-step
verification on first sign-in. Running it again for the same person is safe.
With --no-firebase-lookup the record is linked on first sign-in instead, which
only works once the person's email address is verified in Firebase.
"""
import argparse
import logging
import sys
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .core import audit
from .core.enums import RoleName
from .database import SessionLocal
from .models import User
from .services.users import accounts, ensure_roles

log = logging.getLogger("handlooms.create_admin")


class BootstrapError(RuntimeError):
    """The admin could not be created; the message says what to do."""


def create_admin(
    db: Session,
    email: str,
    full_name: str,
    *,
    phone: str | None = None,
    lookup_uid: Callable[[str], str | None] | None = accounts.get_uid_by_email,
) -> tuple[User, str]:
    """Create or promote an admin. Returns the user and what happened: created, promoted or unchanged.

    `lookup_uid` finds the Firebase user ID for an email; None skips the lookup.
    """
    email = email.strip().lower()
    full_name = full_name.strip()
    if "@" not in email or not full_name:
        raise BootstrapError("Give a valid --email and a non-empty --name")

    uid: str | None = None
    if lookup_uid is not None:
        try:
            uid = lookup_uid(email)
        except Exception as exc:  # credentials missing, network, wrong project
            raise BootstrapError(
                f"Couldn't look up {email} in Firebase ({exc.__class__.__name__}). Check FIREBASE_PROJECT_ID and the "
                "service account settings, or use --no-firebase-lookup."
            ) from exc
        if uid is None:
            raise BootstrapError(
                f"No Firebase login exists for {email}. Add the user in the Firebase console "
                "(Authentication > Users > Add user) first, then run this again."
            )
        other = db.scalar(select(User).where(User.firebase_uid == uid, func.lower(User.email) != email))
        if other is not None:
            raise BootstrapError(f"That Firebase login is already linked to another staff member ({other.email})")

    roles = ensure_roles(db)
    admin_role = roles[RoleName.ADMIN.value]
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        user = User(email=email, full_name=full_name, phone=phone, firebase_uid=uid, is_active=True)
        user.roles = [admin_role]
        db.add(user)
        outcome = "created"
    else:
        if user.firebase_uid and uid and user.firebase_uid != uid:
            raise BootstrapError(
                f"{email} is linked to a different Firebase login; fix it from the admin Users page instead"
            )
        changed = not user.has_role(RoleName.ADMIN) or not user.is_active or (uid and not user.firebase_uid)
        if not user.has_role(RoleName.ADMIN):
            user.roles = [*user.roles, admin_role]
        user.is_active = True
        user.firebase_uid = user.firebase_uid or uid
        outcome = "promoted" if changed else "unchanged"
    db.flush()
    if outcome != "unchanged":
        audit.record(db, actor_id=None, action=f"user.bootstrap_admin.{outcome}", entity_type="user",
                     entity_id=user.id, details={"email": email, "roles": user.role_names, "source": "cli"})
    db.commit()
    db.refresh(user)
    return user, outcome


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Create or promote a Handlooms admin linked to a Firebase login")
    parser.add_argument("--email", required=True, help="Email of the person's existing Firebase login")
    parser.add_argument("--name", required=True, help="Full name shown in the console")
    parser.add_argument("--phone", default=None)
    parser.add_argument("--no-firebase-lookup", action="store_true",
                        help="Don't contact Firebase; link on first sign-in (needs a verified email)")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        try:
            user, outcome = create_admin(
                db, args.email, args.name, phone=args.phone,
                lookup_uid=None if args.no_firebase_lookup else accounts.get_uid_by_email,
            )
        except BootstrapError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    linked = "linked to Firebase" if user.firebase_uid else "links on first sign-in with a verified email"
    print(f"Admin {outcome}: {user.email} (id {user.id}, roles {', '.join(user.role_names)}, {linked}).")
    print("Next: sign in at /admin/login and set up two-step verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
