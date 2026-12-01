"""Firebase Authentication: token verification and staff account management.

Works against the local Firebase Auth emulator (no credentials needed) or a real
Firebase project: set FIREBASE_SERVICE_ACCOUNT_JSON (the JSON itself, raw or
base64, e.g. a secret environment variable) or FIREBASE_CREDENTIALS_FILE, and
unset the emulator host. Credential contents are never logged.
"""
import base64
import binascii
import json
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
    second_factor: str | None  # e.g. "totp" when the session passed MFA
    claims: dict


class TokenVerifier(Protocol):
    def verify(self, token: str) -> VerifiedToken: ...


class InvalidToken(Exception):
    pass


_app: firebase_admin.App | None = None


def parse_service_account(value: str) -> dict:
    """Service-account info from raw JSON or base64-encoded JSON.

    Raises ValueError with a message that never includes the value itself.
    """
    text = value.strip()
    if not text.startswith("{"):
        try:
            text = base64.b64decode(text, validate=False).decode("utf-8").strip()
        except (binascii.Error, ValueError):
            raise ValueError("is neither JSON nor base64-encoded JSON") from None
    try:
        info = json.loads(text)
    except ValueError:
        raise ValueError("is neither JSON nor base64-encoded JSON") from None
    if not isinstance(info, dict) or info.get("type") != "service_account":
        raise ValueError('must be a service-account key (with "type": "service_account")')
    missing = [k for k in ("project_id", "private_key", "client_email") if not info.get(k)]
    if missing:
        raise ValueError("is missing " + ", ".join(missing))
    return info


def service_account_credential(settings) -> credentials.Base | None:
    """The credential for a live project, or None (emulator / application default)."""
    if settings.firebase_auth_emulator_host:
        return None
    if settings.firebase_service_account_json:
        try:
            info = parse_service_account(settings.firebase_service_account_json)
        except ValueError as exc:
            raise RuntimeError(f"FIREBASE_SERVICE_ACCOUNT_JSON {exc}") from None
        return credentials.Certificate(info)
    if settings.firebase_credentials_file:
        return credentials.Certificate(settings.firebase_credentials_file)
    return None


def get_firebase_app() -> firebase_admin.App:
    global _app
    if _app is not None:
        return _app
    settings = get_settings()
    if settings.firebase_auth_emulator_host:
        os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = settings.firebase_auth_emulator_host
    cred = service_account_credential(settings)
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

    def revoke_sessions(self, uid: str) -> None:
        """Sign the person out everywhere (no-op on the emulator, which has no revocation)."""
        if not get_settings().firebase_auth_emulator_host:
            fb_auth.revoke_refresh_tokens(uid, app=get_firebase_app())

    def reset_mfa(self, uid: str) -> int:
        """Remove every second factor (Identity Toolkit REST; the Admin SDK has no API for it)."""
        from .identity_toolkit import IdentityToolkitClient

        removed = IdentityToolkitClient.from_settings().reset_user_mfa(uid)
        self.revoke_sessions(uid)
        return removed
