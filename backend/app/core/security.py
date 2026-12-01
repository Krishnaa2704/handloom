"""FastAPI dependencies for authentication and role-based access control."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from .config import get_settings
from .enums import RoleName
from .errors import AppError
from .firebase import FirebaseTokenVerifier, InvalidToken, TokenVerifier, VerifiedToken

bearer = HTTPBearer(auto_error=False)
_default_verifier = FirebaseTokenVerifier()


def get_token_verifier(request: Request) -> TokenVerifier:
    # Tests replace app.state.token_verifier with a fake.
    return getattr(request.app.state, "token_verifier", None) or _default_verifier


@dataclass
class CurrentUser:
    user: User
    token: VerifiedToken

    @property
    def id(self) -> int:
        return self.user.id

    @property
    def is_admin(self) -> bool:
        return self.user.has_role(RoleName.ADMIN)

    @property
    def is_worker(self) -> bool:
        return self.user.has_role(RoleName.WORKER)

    @property
    def mfa_passed(self) -> bool:
        return bool(self.token.second_factor)

    @property
    def mfa_enrolled(self) -> bool:
        # Firebase asks every enrolled user for the second factor at each sign-in, so a session
        # without one means nothing is enrolled (or it was reset since this sign-in).
        return self.mfa_passed

    @property
    def email_verified(self) -> bool:
        return bool(self.token.email_verified)


def _unauthorized(message: str = "Sign in to continue") -> AppError:
    return AppError(401, "unauthorized", message)


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> CurrentUser:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise _unauthorized()
    try:
        token = verifier.verify(creds.credentials)
    except InvalidToken:
        raise _unauthorized("Your session is invalid or has expired. Sign in again.")

    user = db.scalar(select(User).where(User.firebase_uid == token.uid))
    if user is None and token.email and token.email_verified:
        # Link a pre-created staff record (e.g. after the emulator was reset).
        user = db.scalar(select(User).where(User.email == token.email.lower()))
        if user is not None:
            user.firebase_uid = token.uid
    if user is None:
        raise AppError(403, "not_staff", "This account is not registered as Handlooms staff")
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account has been disabled")

    now = datetime.now(timezone.utc)
    if user.last_login_at is None or now - user.last_login_at > timedelta(minutes=5):
        user.last_login_at = now
    db.commit()
    request.state.user_id = user.id
    return CurrentUser(user=user, token=token)


def require_roles(*roles: RoleName):
    """Require at least one of the given roles.

    Admin access also requires a verified email and, with REQUIRE_ADMIN_MFA (the default), a
    session that passed the second factor (TOTP authenticator app).
    """

    def dependency(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        allowed = [r for r in roles if current.user.has_role(r)]
        if not allowed:
            raise AppError(403, "forbidden", "You do not have permission to do this")
        # If the caller is only allowed through the admin role, enforce email verification and MFA.
        if allowed == [RoleName.ADMIN] and not current.email_verified:
            raise AppError(
                403, "email_unverified", "Admin access needs a verified email address. Verify it and sign in again."
            )
        if allowed == [RoleName.ADMIN] and get_settings().require_admin_mfa and not current.mfa_passed:
            raise AppError(
                403, "mfa_required", "Admin access needs two-step verification. Complete it to continue."
            )
        return current

    return dependency


require_admin = require_roles(RoleName.ADMIN)
require_worker = require_roles(RoleName.WORKER)
require_staff = require_roles(RoleName.ADMIN, RoleName.WORKER)
