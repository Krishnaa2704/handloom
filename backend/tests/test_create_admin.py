"""First-admin bootstrap CLI (python -m app.create_admin)."""
import pytest
from sqlalchemy import select

from app import create_admin as cli
from app.core.firebase import VerifiedToken
from app.main import app
from app.models import User
from app.models.audit import AuditLog
from app.services.users import ensure_roles


def _lookup(mapping):
    return lambda email: mapping.get(email)


def test_creates_admin_linked_to_firebase_login(db):
    user, outcome = cli.create_admin(db, " Owner@Example.com ", "Shop Owner", lookup_uid=_lookup({"owner@example.com": "uid-1"}))
    assert outcome == "created"
    assert user.email == "owner@example.com"
    assert user.firebase_uid == "uid-1"
    assert user.role_names == ["admin"]
    assert user.is_active
    entry = db.scalar(select(AuditLog).where(AuditLog.entity_id == str(user.id)))
    assert entry is not None and entry.action == "user.bootstrap_admin.created"


def test_running_twice_is_safe(db):
    lookup = _lookup({"owner@example.com": "uid-1"})
    cli.create_admin(db, "owner@example.com", "Shop Owner", lookup_uid=lookup)
    user, outcome = cli.create_admin(db, "owner@example.com", "Shop Owner", lookup_uid=lookup)
    assert outcome == "unchanged"
    assert db.query(User).count() == 1


def test_promotes_existing_worker_and_reactivates(db):
    roles = ensure_roles(db)
    worker = User(email="ravi@example.com", full_name="Ravi", is_active=False)
    worker.roles = [roles["worker"]]
    db.add(worker)
    db.commit()
    user, outcome = cli.create_admin(db, "ravi@example.com", "Ravi", lookup_uid=_lookup({"ravi@example.com": "uid-2"}))
    assert outcome == "promoted"
    assert user.role_names == ["admin", "worker"]
    assert user.is_active and user.firebase_uid == "uid-2"


def test_refuses_without_a_firebase_login(db):
    with pytest.raises(cli.BootstrapError, match="No Firebase login"):
        cli.create_admin(db, "nobody@example.com", "Nobody", lookup_uid=_lookup({}))
    assert db.query(User).count() == 0


def test_refuses_when_firebase_is_unreachable(db):
    def broken(email):
        raise ValueError("no credentials")

    with pytest.raises(cli.BootstrapError, match="Couldn't look up"):
        cli.create_admin(db, "owner@example.com", "Owner", lookup_uid=broken)


def test_refuses_a_login_linked_to_someone_else(db):
    roles = ensure_roles(db)
    other = User(email="other@example.com", full_name="Other", firebase_uid="uid-1", is_active=True)
    other.roles = [roles["worker"]]
    db.add(other)
    db.commit()
    with pytest.raises(cli.BootstrapError, match="another staff member"):
        cli.create_admin(db, "owner@example.com", "Owner", lookup_uid=_lookup({"owner@example.com": "uid-1"}))


class VerifiedEmailVerifier:
    def verify(self, token):
        return VerifiedToken(uid="fb-owner", email="owner@example.com", email_verified=True,
                             second_factor="phone", claims={})


def test_without_lookup_links_on_first_verified_sign_in(db, client):
    user, outcome = cli.create_admin(db, "owner@example.com", "Owner", lookup_uid=None)
    assert outcome == "created" and user.firebase_uid is None
    app.state.token_verifier = VerifiedEmailVerifier()
    res = client.get("/auth/me", headers={"Authorization": "Bearer anything"})
    assert res.status_code == 200, res.text
    db.expire_all()
    assert db.get(User, user.id).firebase_uid == "fb-owner"


def test_rejects_bad_input(db):
    with pytest.raises(cli.BootstrapError):
        cli.create_admin(db, "not-an-email", "Owner", lookup_uid=None)
    with pytest.raises(cli.BootstrapError):
        cli.create_admin(db, "owner@example.com", "  ", lookup_uid=None)


def test_cli_main_reports_errors_and_success(monkeypatch, capsys):
    monkeypatch.setattr(cli.accounts, "get_uid_by_email", lambda email: None)
    assert cli.main(["--email", "owner@example.com", "--name", "Owner"]) == 1
    assert "No Firebase login" in capsys.readouterr().err
    assert cli.main(["--email", "owner@example.com", "--name", "Owner", "--no-firebase-lookup"]) == 0
    out = capsys.readouterr().out
    assert "Admin created: owner@example.com" in out
    assert "password" not in out.lower()
