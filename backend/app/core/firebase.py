"""Firebase Authentication: token verification and staff account management.

Works against the local Firebase Auth emulator (no credentials needed) or a real
Firebase project (set FIREBASE_CREDENTIALS_FILE and unset the emulator host).
"""
import logging
import os
from dataclasses import dataclass
from typing import Protocol

import firebase_admin
from firebase_admin import auth as fb_auth
from firebase_admin import credentials

from .config import get_settings

logger = logging.getLogger("handlooms.auth")


@dataclass
class VerifiedToken:
    uid: str
    email: str | None
    email_verified: bool
    second_factor: str | None  # e.g. "phone" when the session passed MFA
    claims: dict


class TokenVerifier(Protocol):
    def verify(self, token: str) -> VerifiedToken: ...


class InvalidToken(Exception):
    pass


_app: firebase_admin.App | None = None


def get_firebase_app() -> firebase_admin.App:
    global _app
    if _app is not None:
        return _app
    settings = get_settings()
    if settings.firebase_auth_emulator_host:
        os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = settings.firebase_auth_emulator_host
    cred = None
    if settings.firebase_credentials_file and not settings.firebase_auth_emulator_host:
        cred = credentials.Certificate(settings.firebase_credentials_file)
    _app = firebase_admin.initialize_app(
        credential=cred, options={"projectId": settings.firebase_project_id}, name="handlooms"
    )
    logger.info(
        "Firebase initialised for project %s (%s)",
        settings.firebase_project_id,
        "emulator " + settings.firebase_auth_emulator_host
        if settings.firebase_auth_emulator_host
        else "live",
    )
    return _app


class FirebaseTokenVerifier:
    def verify(self, token: str) -> VerifiedToken:
        settings = get_settings()
        try:
            claims = fb_auth.verify_id_token(
                token,
                app=get_firebase_app(),
                # Revocation checks need the live Admin API; the emulator does not sign tokens.
                check_revoked=not bool(settings.firebase_auth_emulator_host),
                clock_skew_seconds=10,
            )
        except Exception as exc:  # firebase raises several error types; none should leak
            raise InvalidToken(str(exc)) from exc
        return VerifiedToken(
            uid=claims["uid"],
            email=claims.get("email"),
            email_verified=bool(claims.get("email_verified")),
            second_factor=(claims.get("firebase") or {}).get("sign_in_second_factor"),
            claims=claims,
        )


class StaffAccountManager:
    """Creates and updates staff accounts in Firebase."""

    def create(self, email: str, password: str, display_name: str, uid: str | None = None) -> str:
        user = fb_auth.create_user(
            uid=uid,
            email=email,
            password=password,
            display_name=display_name,
            email_verified=True,  # staff accounts are created by an admin
            app=get_firebase_app(),
        )
        return user.uid

    def get_uid_by_email(self, email: str) -> str | None:
        try:
            return fb_auth.get_user_by_email(email, app=get_firebase_app()).uid
        except fb_auth.UserNotFoundError:
            return None

    def exists(self, uid: str) -> bool:
        try:
            fb_auth.get_user(uid, app=get_firebase_app())
            return True
        except fb_auth.UserNotFoundError:
            return False

    def set_disabled(self, uid: str, disabled: bool) -> None:
        fb_auth.update_user(uid, disabled=disabled, app=get_firebase_app())
        if disabled and not get_settings().firebase_auth_emulator_host:
            fb_auth.revoke_refresh_tokens(uid, app=get_firebase_app())

    def set_password(self, uid: str, password: str) -> None:
        fb_auth.update_user(uid, password=password, app=get_firebase_app())

    def update_profile(self, uid: str, display_name: str) -> None:
        fb_auth.update_user(uid, display_name=display_name, app=get_firebase_app())
