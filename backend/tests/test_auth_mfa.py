"""Zero-cost two-step login: TOTP for admins (mandatory), workers (recommended), customers (optional);
verified email for admins; admin reset of another person's second factors; owner CLIs."""
import pytest
from sqlalchemy import select

from app import auth_setup, reset_mfa
from app.core.identity_toolkit import IdentityToolkitClient, IdentityToolkitError
from app.database import SessionLocal
from app.models.audit import AuditLog
from tests.conftest import ADMIN, auth
from tests.test_users import FakeAccounts


# ---------- admin, worker and customer access ----------
def test_totp_second_factor_passes_admin_check(client, world):
    me = client.get("/auth/me", headers=ADMIN).json()
    assert me["mfa_passed"] is True and me["mfa_enrolled"] is True and me["email_verified"] is True
    assert client.get("/admin/dashboard", headers=ADMIN).status_code == 200


def test_admin_without_second_factor_gets_mfa_required(client, world):
    r = client.get("/admin/users", headers=auth("admin"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    me = client.get("/auth/me", headers=auth("admin")).json()
    assert me["mfa_required"] is True and me["mfa_enrolled"] is False


def test_admin_with_unverified_email_is_denied_even_with_mfa(client, world):
    r = client.get("/admin/dashboard", headers=auth("admin+mfa+unverified"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_unverified"
    # /auth/me still answers so the console can show the "verify your email" state.
    me = client.get("/auth/me", headers=auth("admin+unverified")).json()
    assert me["email_verified"] is False


def test_unverified_check_applies_without_mfa_requirement(client, world, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "require_admin_mfa", False)
    assert client.get("/admin/dashboard", headers=auth("admin")).status_code == 200
    assert client.get("/admin/dashboard", headers=auth("admin+unverified")).json()["error"]["code"] == "email_unverified"


def test_worker_without_mfa_is_allowed(client, world):
    me = client.get("/auth/me", headers=auth("worker")).json()
    assert me["mfa_required"] is False and me["mfa_enrolled"] is False
    assert client.get("/worker/submissions", headers=auth("worker")).status_code == 200


def test_admin_and_worker_uses_worker_routes_without_mfa(client, world):
    assert client.get("/worker/submissions", headers=auth("both")).status_code == 200
    assert client.get("/admin/dashboard", headers=auth("both")).status_code == 403


def test_customers_do_not_need_mfa_or_verified_email(client, world):
    r = client.get("/me/profile", headers=auth("cust-x+unverified"))
    assert r.status_code == 200, r.text
    assert client.get("/me/profile", headers=auth("cust-y+mfa")).status_code == 200


def test_guests_still_browse(client, world):
    assert client.get("/products").status_code == 200


# ---------- admin resets another staff member's two-step login ----------
class ResettableAccounts(FakeAccounts):
    def __init__(self):
        super().__init__()
        self.reset_calls = []

    def reset_mfa(self, uid):
        self.reset_calls.append(uid)
        return 2


@pytest.fixture
def accounts(monkeypatch):
    from app.services import users

    fake = ResettableAccounts()
    monkeypatch.setattr(users, "accounts", fake)
    return fake


def _id(db, uid):
    from app.models import User

    return db.scalar(select(User.id).where(User.firebase_uid == uid))


def test_admin_resets_worker_mfa_with_audit(client, world, db, accounts):
    wid = _id(db, "worker")
    r = client.post(f"/admin/users/{wid}/reset-mfa", headers=ADMIN)
    assert r.status_code == 204 and r.content == b""
    assert accounts.reset_calls == ["worker"]
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "user.mfa_reset"))
    assert entry.entity_id == str(wid) and entry.details["factors_removed"] == 2
    assert entry.details["source"] == "console" and entry.actor_id == _id(db, "admin")


def test_admin_can_reset_another_admin(client, world, db, accounts):
    assert client.post(f"/admin/users/{_id(db, 'admin2')}/reset-mfa", headers=ADMIN).status_code == 204


def test_cannot_reset_own_mfa(client, world, db, accounts):
    r = client.post(f"/admin/users/{_id(db, 'admin')}/reset-mfa", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "self_mfa_reset"
    assert accounts.reset_calls == []


def test_reset_mfa_needs_admin_with_passed_mfa(client, world, db, accounts):
    wid = _id(db, "worker2")
    assert client.post(f"/admin/users/{wid}/reset-mfa", headers=auth("worker")).status_code == 403
    r = client.post(f"/admin/users/{wid}/reset-mfa", headers=auth("admin"))
    assert r.json()["error"]["code"] == "mfa_required"
    assert client.post(f"/admin/users/{wid}/reset-mfa").status_code == 401
    assert client.post("/admin/users/99999/reset-mfa", headers=ADMIN).status_code == 404
    assert accounts.reset_calls == []
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.mfa_reset")) is None


def test_reset_mfa_provider_failure_is_502(client, world, db, monkeypatch, accounts):
    def broken(uid):
        raise IdentityToolkitError("down")

    monkeypatch.setattr(accounts, "reset_mfa", broken)
    r = client.post(f"/admin/users/{_id(db, 'worker')}/reset-mfa", headers=ADMIN)
    assert r.status_code == 502 and r.json()["error"]["code"] == "auth_provider_error"


# ---------- Identity Toolkit client with a fake transport ----------
class FakeTransport:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}
        self.config = {"mfa": {"state": "ENABLED", "enabledProviders": ["PHONE_SMS"],
                               "providerConfigs": [{"state": "ENABLED", "totpProviderConfig": {"adjacentIntervals": 1}},
                                                   {"state": "DISABLED", "otherConfig": {}}]}}
        self.users = {"uid-1": {"localId": "uid-1", "mfaInfo": [
            {"mfaEnrollmentId": "f1", "displayName": "Phone 1", "totpInfo": {}, "enrolledAt": "2026-11-30T10:00:00Z"},
            {"mfaEnrollmentId": "f2", "displayName": "Laptop", "totpInfo": {}}]}}

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        for key, resp in self.responses.items():
            if key in url:
                return resp
        if url.endswith("/config") and method == "GET":
            return 200, self.config
        if "config?updateMask=mfa" in url:
            self.config = {"mfa": body["mfa"]}
            return 200, self.config
        if url.endswith("accounts:lookup"):
            users = [self.users[u] for u in body["localId"] if u in self.users]
            return 200, ({"users": users} if users else {})
        if url.endswith("accounts:update"):
            if body.get("mfa") == {}:
                self.users[body["localId"]].pop("mfaInfo", None)
            return 200, {"localId": body["localId"]}
        return 404, {"error": {"message": "NOT_FOUND"}}


def make_client(transport, token="test-access-token"):
    return IdentityToolkitClient("proj-1", token_provider=lambda: token, transport=transport)


def test_enable_totp_keeps_other_providers_and_sends_update_mask():
    t = FakeTransport()
    mfa = make_client(t).enable_totp(5)
    method, url, headers, body = t.calls[-1]
    assert method == "PATCH"
    assert url == "https://identitytoolkit.googleapis.com/admin/v2/projects/proj-1/config?updateMask=mfa"
    assert headers["Authorization"] == "Bearer test-access-token" and headers["X-Goog-User-Project"] == "proj-1"
    configs = body["mfa"]["providerConfigs"]
    assert {"state": "ENABLED", "totpProviderConfig": {"adjacentIntervals": 5}} in configs
    assert {"state": "DISABLED", "otherConfig": {}} in configs and len(configs) == 2
    assert body["mfa"]["enabledProviders"] == ["PHONE_SMS"] and mfa == body["mfa"]


def test_enable_totp_on_empty_config_and_bounds():
    t = FakeTransport()
    t.config = {}
    make_client(t).enable_totp()
    assert t.calls[-1][3] == {"mfa": {"providerConfigs": [{"state": "ENABLED", "totpProviderConfig": {"adjacentIntervals": 5}}]}}
    with pytest.raises(IdentityToolkitError):
        make_client(t).enable_totp(11)


def test_list_and_reset_user_factors():
    t = FakeTransport()
    c = make_client(t)
    factors = c.list_user_factors("uid-1")
    assert [(f.uid, f.kind, f.display_name) for f in factors] == [("f1", "totp", "Phone 1"), ("f2", "totp", "Laptop")]
    assert t.calls[-1][1] == "https://identitytoolkit.googleapis.com/v1/projects/proj-1/accounts:lookup"
    assert t.calls[-1][3] == {"localId": ["uid-1"]}
    assert c.reset_user_mfa("uid-1") == 2
    assert t.calls[-1][1].endswith("/v1/projects/proj-1/accounts:update")
    assert t.calls[-1][3] == {"localId": "uid-1", "mfa": {}}
    assert c.list_user_factors("uid-1") == []
    with pytest.raises(IdentityToolkitError, match="No Firebase login"):
        c.list_user_factors("missing")


def test_errors_are_clear_and_never_contain_the_token():
    t = FakeTransport({"config": (403, {"error": {"message": "PERMISSION_DENIED"}})})
    with pytest.raises(IdentityToolkitError) as exc:
        make_client(t, token="secret-token-value").get_mfa_config()
    assert "403" in str(exc.value) and "Firebase Authentication Admin" in str(exc.value)
    assert "secret-token-value" not in str(exc.value)


def test_emulator_base_url(monkeypatch):
    from app.core.config import get_settings

    s = get_settings().model_copy(update={"firebase_auth_emulator_host": "localhost:9110", "firebase_project_id": "demo-x"})
    t = FakeTransport()
    c = IdentityToolkitClient.from_settings(s, transport=t)
    c.list_user_factors("uid-1")
    assert t.calls[-1][1] == "http://localhost:9110/identitytoolkit.googleapis.com/v1/projects/demo-x/accounts:lookup"
    assert t.calls[-1][2]["Authorization"] == "Bearer owner"


# ---------- owner CLIs ----------
def test_auth_setup_enable_and_status(capsys):
    t = FakeTransport()
    t.config = {}
    assert auth_setup.main(["enable-totp"], client=make_client(t)) == 0
    out = capsys.readouterr().out
    assert "TOTP two-step login enabled for project proj-1" in out and "TOTP: ENABLED (adjacent intervals 5)" in out
    assert auth_setup.main(["status"], client=make_client(t)) == 0
    assert "TOTP: ENABLED" in capsys.readouterr().out


def test_auth_setup_reports_errors(capsys):
    t = FakeTransport({"config": (400, {"error": {"message": "CONFIGURATION_NOT_FOUND"}})})
    assert auth_setup.main(["status"], client=make_client(t)) == 1
    assert "Identity Platform" in capsys.readouterr().err


def _audit_rows():
    with SessionLocal() as s:
        return s.scalars(select(AuditLog).where(AuditLog.action == "user.mfa_reset")).all()


def test_reset_mfa_cli_needs_confirmation(world, capsys):
    t = FakeTransport()
    code = reset_mfa.run("Admin@Example.com", yes=False, client=make_client(t),
                         lookup_uid=lambda e: "uid-1", ask=lambda prompt: "no")
    assert code == 1 and "Cancelled" in capsys.readouterr().out
    assert not any(c[1].endswith("accounts:update") for c in t.calls) and _audit_rows() == []


def test_reset_mfa_cli_resets_and_audits(world, capsys):
    t = FakeTransport()
    revoked = []
    code = reset_mfa.run("admin@example.com", yes=False, client=make_client(t), lookup_uid=lambda e: "uid-1",
                         ask=lambda prompt: "reset", revoke=revoked.append)
    assert code == 0 and revoked == ["uid-1"]
    assert "Removed 2 second factor(s)" in capsys.readouterr().out
    [row] = _audit_rows()
    assert row.actor_id is None and row.details == {"email": "admin@example.com", "factors_removed": 2, "source": "cli"}
    # Nothing left: a second run changes nothing and asks nothing.
    assert reset_mfa.run("admin@example.com", yes=True, client=make_client(t), lookup_uid=lambda e: "uid-1") == 0
    assert len(_audit_rows()) == 1


def test_reset_mfa_cli_unknown_email(world, capsys):
    assert reset_mfa.run("nobody@example.com", yes=True, client=make_client(FakeTransport()),
                         lookup_uid=lambda e: None) == 1
    assert "no Firebase login" in capsys.readouterr().err
