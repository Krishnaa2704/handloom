"""Optional customer accounts: provisioning, separation from staff, own-data access, wishlist, enquiries, privacy."""
import os

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.firebase import VerifiedToken
from app.database import engine
from app.main import app
from tests.conftest import ADMIN, BACKEND, WORKER, FakeVerifier, auth
from tests.test_media_ai_enquiries import admin_product

FORM = {"name": "Meera Rao", "email": "meera@example.com"}


class CustomerVerifier(FakeVerifier):
    """Same tokens as FakeVerifier, plus an email `<uid>@example.com` (unverified for customers)."""

    def verify(self, token: str) -> VerifiedToken:
        t = super().verify(token)
        t.email = f"{t.uid}@example.com"
        if t.uid not in {"admin", "admin2", "both", "worker", "worker2", "disabled"}:
            t.email_verified = False  # customers start unverified; staff tokens stay as FakeVerifier made them
        return t


@pytest.fixture
def cc(client):
    app.state.token_verifier = CustomerVerifier()
    yield client
    app.state.token_verifier = FakeVerifier()


A = auth("cust-a")
B = auth("cust-b")


def published(cc, world, **kw):
    return admin_product(cc, world, publish=True, **kw)


# ---------- provisioning and separation from staff ----------
def test_first_sign_in_creates_customer_once(cc, world, db):
    r = cc.get("/me/profile", headers=A)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == "cust-a@example.com" and body["email_verified"] is False
    assert body["marketing_consent"] is False and body["marketing_consent_at"] is None
    assert r.headers["cache-control"] == "no-store"
    cc.get("/me/profile", headers=A)
    assert db.execute(text("SELECT count(*) FROM customers")).scalar() == 1
    assert db.execute(text("SELECT count(*) FROM users WHERE firebase_uid='cust-a'")).scalar() == 0
    logs = cc.get("/admin/audit-logs?action=customer.register", headers=ADMIN).json()
    assert logs["total"] == 1


def test_customer_routes_need_valid_token(cc, world):
    assert cc.get("/me/profile").status_code == 401
    assert cc.get("/me/profile", headers=auth("bad")).status_code == 401


def test_customer_cannot_use_staff_routes(cc, world):
    cc.get("/me/profile", headers=A)
    for method, path in [("get", "/auth/me"), ("get", "/admin/dashboard"), ("get", "/admin/customers"),
                         ("get", "/worker/submissions"), ("post", "/admin/products/1/publish")]:
        r = getattr(cc, method)(path, headers=A)
        assert r.status_code == 403, path
        assert r.json()["error"]["code"] == "not_staff"


def test_client_sent_roles_are_rejected(cc, world):
    r = cc.patch("/me/profile", headers=A, json={"full_name": "Asha", "roles": ["admin"]})
    assert r.status_code == 422
    assert cc.get("/admin/dashboard", headers=auth("cust-a+mfa")).status_code == 403


def test_staff_keep_exact_access_when_using_account_area(cc, world):
    assert cc.get("/me/profile", headers=ADMIN).status_code == 200
    assert cc.get("/me/profile", headers=WORKER).status_code == 200
    assert cc.get("/admin/dashboard", headers=ADMIN).status_code == 200
    assert cc.get("/worker/submissions", headers=WORKER).status_code == 200
    # ...and gain nothing: the worker is still not an admin, the admin still needs MFA.
    assert cc.get("/admin/dashboard", headers=WORKER).status_code == 403
    assert cc.get("/admin/dashboard", headers=auth("admin")).json()["error"]["code"] == "mfa_required"
    me = cc.get("/auth/me", headers=ADMIN).json()
    assert me["roles"] == ["admin"]
    staff = cc.get("/admin/users", headers=ADMIN).json()
    assert len(staff) == 6  # customer records never appear in the staff list


# ---------- profile ----------
def test_profile_update_and_consent_timestamp(cc, world):
    r = cc.patch("/me/profile", headers=A, json={"full_name": "  Asha   Rao ", "phone": "+91 98480 00000",
                                                  "city": "Hyderabad"})
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "Asha Rao" and r.json()["marketing_consent"] is False
    r = cc.patch("/me/profile", headers=A, json={"marketing_consent": True})
    assert r.json()["marketing_consent"] is True and r.json()["marketing_consent_at"]
    given = r.json()["marketing_consent_at"]
    r = cc.patch("/me/profile", headers=A, json={"marketing_consent": False})
    assert r.json()["marketing_consent"] is False and r.json()["marketing_consent_at"] >= given
    assert r.json()["city"] == "Hyderabad"  # untouched fields stay
    assert cc.patch("/me/profile", headers=A, json={"phone": "call me"}).status_code == 422
    logs = cc.get("/admin/audit-logs?action=customer.", headers=ADMIN).json()["items"]
    assert {"customer.profile_update", "customer.marketing_consent"} <= {log["action"] for log in logs}
    assert all("Hyderabad" not in str(log["details"]) for log in logs)


def test_customers_only_see_their_own_profile(cc, world):
    cc.patch("/me/profile", headers=A, json={"full_name": "Asha Rao"})
    b = cc.get("/me/profile", headers=B).json()
    assert b["full_name"] is None and b["email"] == "cust-b@example.com"


# ---------- wishlist ----------
def test_wishlist_merge_published_only_and_isolated(cc, world):
    p1 = published(cc, world, sku="W-1", name="Saree One")
    p2 = published(cc, world, sku="W-2", name="Saree Two")
    draft = admin_product(cc, world, sku="W-3", name="Hidden Draft")
    r = cc.put("/me/wishlist", headers=A, json={"product_ids": [p1["id"]]})
    assert r.status_code == 200 and r.json()["product_ids"] == [p1["id"]]
    # A browser's guest list merges in: nothing is lost, drafts and unknown ids are skipped.
    r = cc.put("/me/wishlist", headers=A, json={"product_ids": [p2["id"], draft["id"], 999999, p1["id"]]})
    assert r.json()["product_ids"] == [p2["id"], p1["id"]]
    assert r.json()["items"][0]["slug"] == p2["slug"]
    # B's list is separate.
    assert cc.get("/me/wishlist", headers=B).json()["product_ids"] == []
    assert cc.delete(f"/me/wishlist/{p1['id']}", headers=B).json()["product_ids"] == []
    assert cc.get("/me/wishlist", headers=A).json()["product_ids"] == [p2["id"], p1["id"]]
    # Removal, and unpublished sarees disappear from responses.
    assert cc.delete(f"/me/wishlist/{p1['id']}", headers=A).json()["product_ids"] == [p2["id"]]
    cc.post(f"/admin/products/{p2['id']}/unpublish", headers=ADMIN)
    assert cc.get("/me/wishlist", headers=A).json()["product_ids"] == []
    assert cc.put("/me/wishlist", headers=A, json={"product_ids": [0]}).status_code == 422


# ---------- enquiries ----------
def test_enquiry_linked_only_with_token(cc, world, db):
    p = published(cc, world)
    r = cc.post("/enquiries", headers=A, json={**FORM, "items": [{"product_id": p["id"], "quantity": 2}]})
    assert r.status_code == 201 and r.json()["linked_to_account"] is True
    # A guest using the same email is not linked, now or later.
    guest = cc.post("/enquiries", json={**FORM, "email": "cust-a@example.com", "message": "hello"})
    assert guest.status_code == 201 and guest.json()["linked_to_account"] is False
    # A bad token falls back to a guest enquiry rather than losing the lead.
    bad = cc.post("/enquiries", headers=auth("bad"), json={**FORM, "message": "hi"})
    assert bad.status_code == 201 and bad.json()["linked_to_account"] is False
    mine = cc.get("/me/enquiries", headers=A).json()
    assert mine["total"] == 1
    e = mine["items"][0]
    assert e["reference"] == r.json()["reference"] and e["status"] == "new"
    assert e["items"][0]["quantity"] == 2 and e["items"][0]["product_available"] is True
    assert "staff_notes" not in e and "email" not in e
    assert cc.get("/me/enquiries", headers=B).json()["total"] == 0
    linked = db.execute(text("SELECT count(*) FROM enquiries WHERE customer_id IS NOT NULL")).scalar()
    assert linked == 1
    admin_view = cc.get(f"/admin/enquiries?q={r.json()['reference']}", headers=ADMIN).json()["items"][0]
    assert admin_view["customer_id"] is not None


def test_my_enquiries_newest_first_paginated_and_spam_hidden(cc, world):
    refs = [cc.post("/enquiries", headers=A, json={"channel": "whatsapp", "message": f"m{n}"}).json()["reference"]
            for n in range(3)]
    page1 = cc.get("/me/enquiries?page_size=2", headers=A).json()
    assert page1["total"] == 3 and page1["pages"] == 2
    assert [e["reference"] for e in page1["items"]] == refs[::-1][:2]
    lead = cc.get(f"/admin/enquiries?q={refs[0]}", headers=ADMIN).json()["items"][0]
    cc.patch(f"/admin/enquiries/{lead['id']}", headers=ADMIN, json={"status": "spam", "staff_notes": "secret"})
    last = cc.get("/me/enquiries?page=2&page_size=2", headers=A).json()["items"][0]
    assert last["status"] == "closed" and "secret" not in str(last)


def test_guest_enquiries_unchanged(cc, world):
    p = published(cc, world)
    body = {**FORM, "items": [{"product_id": p["id"]}], "idempotency_key": "guest-key-0001"}
    first = cc.post("/enquiries", json=body)
    again = cc.post("/enquiries", json=body)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["reference"] == again.json()["reference"]
    # Replaying a guest's key while signed in returns it but never links it.
    replay = cc.post("/enquiries", headers=A, json=body)
    assert replay.status_code == 200 and replay.json()["linked_to_account"] is False
    assert cc.get("/me/enquiries", headers=A).json()["total"] == 0
    hp = cc.post("/enquiries", headers=A, json={**FORM, "message": "x", "website": "http://spam"})
    assert hp.json()["id"] == 0


# ---------- privacy ----------
def test_export_contains_only_own_data(cc, world):
    p = published(cc, world)
    cc.patch("/me/profile", headers=A, json={"full_name": "Asha Rao", "phone": "+91 90000 11111"})
    cc.put("/me/wishlist", headers=A, json={"product_ids": [p["id"]]})
    cc.post("/enquiries", headers=A, json={**FORM, "items": [{"product_id": p["id"]}]})
    cc.patch("/me/profile", headers=B, json={"full_name": "Bina Shah"})
    cc.post("/enquiries", headers=B, json={"name": "Bina Shah", "email": "bina@example.com", "message": "B's"})
    r = cc.get("/me/export", headers=A)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["profile"]["full_name"] == "Asha Rao" and data["account"]["email"] == "cust-a@example.com"
    assert [w["product_id"] for w in data["wishlist"]] == [p["id"]]
    assert len(data["enquiries"]) == 1 and data["enquiries"][0]["name"] == "Meera Rao"
    assert "Bina" not in r.text and "bina@example.com" not in r.text and "staff_notes" not in r.text


def test_delete_request_recorded_audited_and_handled_by_admin(cc, world, db):
    r = cc.post("/me/delete-request", headers=A, json={"reason": "No longer needed"})
    assert r.status_code == 201 and r.json()["status"] == "pending"
    again = cc.post("/me/delete-request", headers=A)
    assert again.status_code == 200 and again.json()["requested_at"] == r.json()["requested_at"]
    assert cc.get("/me/profile", headers=A).json()["deletion_requested_at"]
    assert cc.get("/me/profile", headers=B).json()["deletion_requested_at"] is None
    assert cc.get("/admin/audit-logs?action=customer.delete_request", headers=ADMIN).json()["total"] == 1

    listing = cc.get("/admin/customers?pending_deletion=true", headers=ADMIN).json()
    assert listing["total"] == 1
    row = listing["items"][0]
    assert row["email"] == "cust-a@example.com" and row["pending_deletion_request"]["reason"] == "No longer needed"
    assert cc.get("/admin/customers", headers=WORKER).status_code == 403
    assert cc.get("/admin/customers", headers=auth("admin")).status_code == 403  # MFA
    url = f"/admin/customers/{row['id']}/deletion-request/handled"
    assert cc.post(url, headers=WORKER).status_code == 403
    assert cc.post(url, headers=ADMIN, json={"note": "Firebase login removed"}).status_code == 200
    assert cc.post(url, headers=ADMIN).status_code == 409
    assert cc.get("/admin/customers?pending_deletion=true", headers=ADMIN).json()["total"] == 0
    assert cc.get("/admin/audit-logs?action=customer.delete_request_handled", headers=ADMIN).json()["total"] == 1
    # Nothing was hard-deleted.
    assert db.execute(text("SELECT count(*) FROM customers")).scalar() == 2
    assert cc.post("/admin/customers/99999/deletion-request/handled", headers=ADMIN).status_code == 404


def test_admin_customer_list_counts_enquiries(cc, world):
    cc.patch("/me/profile", headers=A, json={"full_name": "Asha Rao"})
    for _ in range(2):
        cc.post("/enquiries", headers=A, json={"channel": "whatsapp", "message": "hi"})
    cc.get("/me/profile", headers=B)
    rows = {r["email"]: r for r in cc.get("/admin/customers", headers=ADMIN).json()["items"]}
    assert rows["cust-a@example.com"]["enquiry_count"] == 2 and rows["cust-a@example.com"]["full_name"] == "Asha Rao"
    assert rows["cust-b@example.com"]["enquiry_count"] == 0
    assert cc.get("/admin/customers?q=asha", headers=ADMIN).json()["total"] == 1


def test_public_responses_never_include_customer_details(cc, world):
    p = published(cc, world)
    cc.patch("/me/profile", headers=A, json={"full_name": "Asha Rao"})
    cc.put("/me/wishlist", headers=A, json={"product_ids": [p["id"]]})
    for path in ["/products", f"/products/{p['slug']}", "/site"]:
        body = cc.get(path).text
        assert "cust-a" not in body and "Asha Rao" not in body


# ---------- migration ----------
def test_migration_round_trip_keeps_existing_rows(cc, world):
    p = published(cc, world)
    cc.post("/enquiries", json={**FORM, "items": [{"product_id": p["id"]}]})
    cc.post("/enquiries", headers=A, json={**FORM, "message": "signed in"})
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    parent = ScriptDirectory.from_config(cfg).get_revision("0004_customers").down_revision

    def count(sql):
        with engine.connect() as conn:
            return conn.execute(text(sql)).scalar()

    try:
        command.downgrade(cfg, parent)
        assert count("SELECT count(*) FROM enquiries") == 2
        assert count("SELECT to_regclass('customers') IS NULL")
        command.upgrade(cfg, "head")
        assert count("SELECT count(*) FROM enquiries") == 2
        assert count("SELECT count(*) FROM enquiries WHERE customer_id IS NOT NULL") == 0
    finally:
        command.upgrade(cfg, "head")
    assert cc.get("/me/profile", headers=A).status_code == 200
