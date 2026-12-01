"""Small Identity Toolkit (Firebase Auth / Identity Platform) REST client for MFA administration.

The Python Admin SDK has no API for the project's MFA configuration or for removing a user's
second factors, so these calls go to the REST API with the service-account credentials
(scope cloud-platform). Against the local Auth emulator the same paths are served under
http://<emulator host>/identitytoolkit.googleapis.com with the fixed "owner" token.

Access tokens, keys and request bodies are never logged or put in error messages.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .config import get_settings

logger = logging.getLogger("handlooms.identity_toolkit")

SCOPE = "https://www.googleapis.com/auth/cloud-platform"
LIVE_BASE_URL = "https://identitytoolkit.googleapis.com"
DEFAULT_TIMEOUT_S = 15.0

# transport(method, url, headers, body) -> (status_code, parsed JSON or {})
Transport = Callable[[str, str, dict[str, str], dict | None], tuple[int, dict]]


class IdentityToolkitError(RuntimeError):
    """A call failed; the message is safe to show (no tokens or keys)."""


@dataclass
class EnrolledFactor:
    uid: str  # mfaEnrollmentId
    kind: str  # "totp", "phone" or "unknown"
    display_name: str | None
    enrolled_at: str | None


def _requests_transport(timeout: float) -> Transport:
    import requests

    session = requests.Session()

    def send(method: str, url: str, headers: dict[str, str], body: dict | None) -> tuple[int, dict]:
        try:
            resp = session.request(method, url, headers=headers, json=body, timeout=timeout)
        except requests.Timeout:
            raise IdentityToolkitError(f"Identity Toolkit did not answer within {timeout:.0f}s") from None
        except requests.RequestException as exc:
            raise IdentityToolkitError(f"Couldn't reach Identity Toolkit ({exc.__class__.__name__})") from None
        try:
            data = resp.json() if resp.content else {}
        except ValueError:
            data = {}
        return resp.status_code, data if isinstance(data, dict) else {}

    return send


def _service_account_token_provider(settings) -> Callable[[], str]:
    """Returns a function giving a fresh OAuth access token for the service account."""
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import service_account

    from .firebase import parse_service_account

    if settings.firebase_service_account_json:
        try:
            info = parse_service_account(settings.firebase_service_account_json)
        except ValueError as exc:
            raise IdentityToolkitError(f"FIREBASE_SERVICE_ACCOUNT_JSON {exc}") from None
        creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    elif settings.firebase_credentials_file:
        creds = service_account.Credentials.from_service_account_file(settings.firebase_credentials_file, scopes=[SCOPE])
    else:
        import google.auth

        creds, _ = google.auth.default(scopes=[SCOPE])

    def token() -> str:
        if not creds.valid:
            try:
                creds.refresh(GoogleRequest())
            except Exception as exc:
                raise IdentityToolkitError(
                    f"Couldn't get an access token for the service account ({exc.__class__.__name__}). "
                    "Check the key and the system clock."
                ) from None
        return creds.token

    return token


class IdentityToolkitClient:
    def __init__(
        self,
        project_id: str,
        *,
        base_url: str = LIVE_BASE_URL,
        token_provider: Callable[[], str] | None = None,
        transport: Transport | None = None,
        timeout: float = DEFAULT_TIMEOUT_S,
    ):
        if not project_id:
            raise IdentityToolkitError("FIREBASE_PROJECT_ID is not set")
        self.project_id = project_id
        self.base_url = base_url.rstrip("/")
        self._token = token_provider or (lambda: "owner")
        self._transport = transport or _requests_transport(timeout)

    @classmethod
    def from_settings(cls, settings=None, *, transport: Transport | None = None) -> IdentityToolkitClient:
        s = settings or get_settings()
        if s.firebase_auth_emulator_host:
            # The emulator accepts the fixed "owner" token for admin calls.
            return cls(s.firebase_project_id, base_url=f"http://{s.firebase_auth_emulator_host}/identitytoolkit.googleapis.com",
                       transport=transport)
        return cls(s.firebase_project_id, token_provider=_service_account_token_provider(s), transport=transport)

    # ---------- low level ----------
    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self._token()}",
            "Content-Type": "application/json",
            # Bill/quota the call to the project itself (needed for user credentials; harmless otherwise).
            "X-Goog-User-Project": self.project_id,
        }
        status, data = self._transport(method, f"{self.base_url}{path}", headers, body)
        if status >= 400:
            err = data.get("error") if isinstance(data.get("error"), dict) else {}
            message = str(err.get("message") or f"HTTP {status}")[:300]
            logger.warning("Identity Toolkit %s %s failed: %s %s", method, path.split("?")[0], status, message)
            hint = ""
            if status in (401, 403):
                hint = " The service account needs the Firebase Authentication Admin role."
            elif "CONFIGURATION_NOT_FOUND" in message or "Identity Platform" in message:
                hint = " Upgrade the project to Firebase Authentication with Identity Platform first."
            raise IdentityToolkitError(f"Identity Toolkit refused the request ({status}: {message}).{hint}")
        return data

    # ---------- project configuration ----------
    def get_mfa_config(self) -> dict:
        """The project's `mfa` configuration ({} when none is set)."""
        data = self._call("GET", f"/admin/v2/projects/{self.project_id}/config")
        return data.get("mfa") or {}

    def enable_totp(self, adjacent_intervals: int = 5) -> dict:
        """Turn on TOTP second factors, keeping other provider configs (e.g. SMS) as they are."""
        if not 0 <= adjacent_intervals <= 10:
            raise IdentityToolkitError("adjacent_intervals must be between 0 and 10")
        current = self.get_mfa_config()
        others = [p for p in current.get("providerConfigs") or [] if "totpProviderConfig" not in p]
        mfa: dict[str, Any] = {
            k: v for k, v in current.items() if k != "providerConfigs"
        }
        mfa["providerConfigs"] = [
            *others,
            {"state": "ENABLED", "totpProviderConfig": {"adjacentIntervals": adjacent_intervals}},
        ]
        data = self._call("PATCH", f"/admin/v2/projects/{self.project_id}/config?updateMask=mfa", {"mfa": mfa})
        return data.get("mfa") or {}

    # ---------- users ----------
    def _lookup(self, uid: str) -> dict:
        data = self._call("POST", f"/v1/projects/{self.project_id}/accounts:lookup", {"localId": [uid]})
        users = data.get("users") or []
        if not users:
            raise IdentityToolkitError("No Firebase login exists for that user")
        return users[0]

    def list_user_factors(self, uid: str) -> list[EnrolledFactor]:
        factors = []
        for f in self._lookup(uid).get("mfaInfo") or []:
            kind = "totp" if "totpInfo" in f else "phone" if ("phoneInfo" in f or "unobfuscatedPhoneInfo" in f) else "unknown"
            factors.append(EnrolledFactor(uid=f.get("mfaEnrollmentId", ""), kind=kind,
                                          display_name=f.get("displayName"), enrolled_at=f.get("enrolledAt")))
        return factors

    def reset_user_mfa(self, uid: str) -> int:
        """Remove every second factor of a user. Returns how many were removed."""
        count = len(self.list_user_factors(uid))
        # An empty `mfa` object clears all enrollments (what the Admin SDKs send for enrolledFactors=None).
        self._call("POST", f"/v1/projects/{self.project_id}/accounts:update", {"localId": uid, "mfa": {}})
        return count


def describe_mfa_config(mfa: dict) -> str:
    """One human-readable line per provider, for the status CLI."""
    lines = [f"MFA state: {mfa.get('state', 'DISABLED')}"]
    if mfa.get("enabledProviders"):
        lines.append("Enabled providers: " + ", ".join(mfa["enabledProviders"]))
    for p in mfa.get("providerConfigs") or []:
        if "totpProviderConfig" in p:
            lines.append(f"TOTP: {p.get('state', 'DISABLED')} (adjacent intervals "
                         f"{p['totpProviderConfig'].get('adjacentIntervals', 'default')})")
        else:
            lines.append("Other provider: " + json.dumps({k: v for k, v in p.items()}, sort_keys=True))
    if not any("totpProviderConfig" in p for p in mfa.get("providerConfigs") or []):
        lines.append("TOTP: not configured (run: python -m app.auth_setup enable-totp)")
    return "\n".join(lines)
