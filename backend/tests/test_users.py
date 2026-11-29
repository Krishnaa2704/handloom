import pytest

from tests.conftest import ADMIN, auth


class FakeAccounts:
    def __init__(self):
        self.users, self.disabled = {}, set()

    def create(self, email, password, display_name, uid=None):
        uid = uid or f"fb-{len(self.users) + 1}"
        self.users[email] = uid
        return uid

    def get_uid_by_email(self, email):
        return self.users.get(email)

    def exists(self, uid):
        return uid in self.users.values()

    def set_disabled(self, uid, disabled):
        (self.disabled.add if disabled else self.disabled.discard)(uid)

    def set_password(self, uid, password):
        pass

    def update_profile(self, uid, display_name):
        pass


@pytest.fixture
def accounts(monkeypatch):
    from app.services import users

    fake = FakeAccounts()
    monkeypatch.setattr(users, "accounts", fake)
    return fake


def test_admin_creates_worker_who_can_sign_in(client, world, accounts):
    r = client.post("/admin/users", headers=ADMIN, json={
        "email": "New.Weaver@Example.com", "full_name": "New Weaver", "password": "weaving2026", "roles": ["worker"]})
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "new.weaver@example.com" and r.json()["has_login"]
    uid = accounts.users["new.weaver@example.com"]
    assert client.get("/worker/submissions", headers=auth(uid)).status_code == 200


def test_weak_password_and_duplicate_email(client, world, accounts):
    body = {"email": "x@example.com", "full_name": "X Person", "password": "short", "roles": ["worker"]}
    assert client.post("/admin/users", headers=ADMIN, json=body).status_code == 422
    body.update(email="worker@example.com", password="longenough123")
    assert client.post("/admin/users", headers=ADMIN, json=body).status_code == 409


def test_disable_user_blocks_access(client, world, accounts):
    users = client.get("/admin/users", headers=ADMIN).json()
    worker = next(u for u in users if u["email"] == "worker@example.com")
    r = client.patch(f"/admin/users/{worker['id']}", headers=ADMIN, json={"is_active": False})
    assert r.json()["is_active"] is False and "worker" in accounts.disabled
    assert client.get("/worker/submissions", headers=auth("worker")).status_code == 403


def test_admin_cannot_lock_themselves_out(client, world, accounts):
    me = client.get("/auth/me", headers=ADMIN).json()
    r = client.patch(f"/admin/users/{me['id']}", headers=ADMIN, json={"roles": ["worker"]})
    assert r.json()["error"]["code"] == "self_lockout"
    r = client.patch(f"/admin/users/{me['id']}", headers=ADMIN, json={"is_active": False})
    assert r.json()["error"]["code"] == "self_lockout"
