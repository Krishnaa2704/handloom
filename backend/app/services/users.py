"""Staff accounts: database records plus matching Firebase logins."""
import logging

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.config import get_settings
from ..core.enums import RoleName
from ..core.errors import AppError, conflict, not_found
from ..core.firebase import StaffAccountManager
from ..core.security import CurrentUser
from ..models import Role, User
from ..schemas.user import StaffCreate, StaffOut, StaffUpdate

logger = logging.getLogger("handlooms.users")
accounts = StaffAccountManager()


def staff_out(u: User) -> StaffOut:
    return StaffOut(
        id=u.id, email=u.email, full_name=u.full_name, phone=u.phone, roles=u.role_names,
        is_active=u.is_active, has_login=bool(u.firebase_uid), last_login_at=u.last_login_at,
        created_at=u.created_at,
    )


def ensure_roles(db: Session) -> dict[str, Role]:
    roles = {r.name: r for r in db.scalars(select(Role))}
    for name, desc in ((RoleName.ADMIN, "Full access, publishing and settings"), (RoleName.WORKER, "Creates and submits product drafts")):
        if name.value not in roles:
            role = Role(name=name.value, description=desc)
            db.add(role)
            roles[name.value] = role
    db.flush()
    return roles


def create_staff(db: Session, data: StaffCreate, actor: CurrentUser | None, request: Request | None, uid: str | None = None) -> User:
    email = data.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise conflict("A staff member with this email already exists", "duplicate_email")
    roles = ensure_roles(db)
    try:
        existing_uid = accounts.get_uid_by_email(email)
        if existing_uid:
            firebase_uid = existing_uid
            accounts.set_password(firebase_uid, data.password)
        else:
            firebase_uid = accounts.create(email, data.password, data.full_name, uid=uid)
    except AppError:
        raise
    except Exception as exc:
        logger.warning("Firebase account creation failed: %s", exc)
        raise AppError(502, "auth_provider_error", "Couldn't create the login in Firebase. Check the auth service is running.")
    user = User(email=email, full_name=data.full_name, phone=data.phone, firebase_uid=firebase_uid, is_active=True)
    user.roles = [roles[r] for r in sorted(set(data.roles))]
    db.add(user)
    db.flush()
    audit.record(db, actor_id=actor.id if actor else None, action="user.create", entity_type="user", entity_id=user.id,
                 details={"email": email, "roles": user.role_names}, request=request)
    db.commit()
    db.refresh(user)
    return user


def update_staff(db: Session, user_id: int, data: StaffUpdate, actor: CurrentUser, request: Request) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("Staff member")
    roles = ensure_roles(db)
    details = data.model_dump(exclude_none=True, exclude={"password"})
    if user.id == actor.id:
        if data.roles is not None and RoleName.ADMIN.value not in data.roles:
            raise AppError(409, "self_lockout", "You can't remove your own admin role")
        if data.is_active is False:
            raise AppError(409, "self_lockout", "You can't disable your own account")
    if data.roles is not None and RoleName.ADMIN.value not in data.roles and user.has_role(RoleName.ADMIN):
        other_admins = [u for u in db.scalars(select(User).where(User.is_active.is_(True), User.id != user.id)) if u.has_role(RoleName.ADMIN)]
        if not other_admins:
            raise AppError(409, "last_admin", "At least one active admin is required")
    try:
        if user.firebase_uid:
            if data.is_active is not None and data.is_active != user.is_active:
                accounts.set_disabled(user.firebase_uid, not data.is_active)
            if data.password:
                accounts.set_password(user.firebase_uid, data.password)
                details["password_changed"] = True
            if data.full_name and data.full_name != user.full_name:
                accounts.update_profile(user.firebase_uid, data.full_name)
    except Exception as exc:
        logger.warning("Firebase update failed: %s", exc)
        raise AppError(502, "auth_provider_error", "Couldn't update the login in Firebase. Check the auth service is running.")
    if data.full_name is not None:
        user.full_name = data.full_name
    if data.phone is not None:
        user.phone = data.phone or None
    if data.roles is not None:
        user.roles = [roles[r] for r in sorted(set(data.roles))]
    if data.is_active is not None:
        user.is_active = data.is_active
    audit.record(db, actor_id=actor.id, action="user.update", entity_type="user", entity_id=user.id, details=details, request=request)
    db.commit()
    db.refresh(user)
    return user


def reset_staff_mfa(db: Session, user_id: int, actor: CurrentUser, request: Request) -> None:
    """Remove all second factors of another staff member and sign them out everywhere."""
    user = db.get(User, user_id)
    if user is None:
        raise not_found("Staff member")
    if user.id == actor.id:
        raise AppError(409, "self_mfa_reset", "You can't reset your own two-step login; ask another admin")
    if not user.firebase_uid:
        raise AppError(409, "no_login", "This staff member has no login yet")
    try:
        removed = accounts.reset_mfa(user.firebase_uid)
    except Exception as exc:
        logger.warning("Two-step login reset failed: %s", exc)
        raise AppError(502, "auth_provider_error", "Couldn't reset two-step login in Firebase. Try again later.")
    audit.record(db, actor_id=actor.id, action="user.mfa_reset", entity_type="user", entity_id=user.id,
                 details={"email": user.email, "factors_removed": removed, "source": "console"}, request=request)
    db.commit()


DEMO_UIDS = {"admin": "demo-admin-uid", "worker": "demo-worker-uid"}


def bootstrap_demo_users(db: Session) -> None:
    """Development only: make sure the demo admin and worker can sign in.

    The Firebase emulator forgets accounts when it restarts, so this runs at
    backend start-up and re-creates the logins with fixed UIDs.
    """
    settings = get_settings()
    # Never in staging/production, even if SEED_DEMO_USERS slipped through (config checks also refuse it).
    if settings.is_deployed or not settings.seed_demo_users or not settings.firebase_auth_emulator_host:
        return
    roles = ensure_roles(db)
    demo = (
        ("admin", settings.demo_admin_email, settings.demo_admin_password, "Asha Admin", [RoleName.ADMIN.value]),
        ("worker", settings.demo_worker_email, settings.demo_worker_password, "Ravi Weaver", [RoleName.WORKER.value]),
    )
    for key, email, password, name, role_names in demo:
        uid = DEMO_UIDS[key]
        try:
            if not accounts.exists(uid):
                other = accounts.get_uid_by_email(email)
                if other and other != uid:
                    uid = other
                else:
                    accounts.create(email, password, name, uid=uid)
        except Exception as exc:
            logger.warning("Could not reach the Firebase emulator to create %s: %s", email, exc)
            return
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, full_name=name, is_active=True)
            user.roles = [roles[r] for r in role_names]
            db.add(user)
        user.firebase_uid = uid
    db.commit()
    logger.info("Demo staff logins are ready (%s, %s)", settings.demo_admin_email, settings.demo_worker_email)
