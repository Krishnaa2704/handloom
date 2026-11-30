"""Inventory: constraints, ledger, locking, idempotency, transfers, counts, CSV import,
worker restrictions, derived public availability and sold-out policies, migration round trip."""
import os
import threading
import uuid

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.config import get_settings
from app.database import SessionLocal, engine
from app.models import InventoryBalance, Location, Product, StockMovement, User
from app.schemas.inventory import WorkerMovementIn
from app.services import availability
from app.services import inventory as inv
from app.core.firebase import VerifiedToken
from app.core.security import CurrentUser
from tests.conftest import ADMIN, BACKEND, WORKER, WORKER2, auth, image_bytes, product_payload

FORBIDDEN_PUBLIC_KEYS = {"on_hand", "in_transit", "stock_quantity", "quantity", "balance", "balance_after", "units"}


def key() -> str:
    return uuid.uuid4().hex


def make_product(client, world, name, *, publish=True, variants=None, availability_=None, price="20000.00"):
    payload = product_payload(world, name=name, price=price, compare_at_price=None)
    if variants is not None:
        payload["variants"] = variants
    if availability_:
        payload["availability"] = availability_
    r = client.post("/admin/products", json=payload, headers=ADMIN)
    assert r.status_code == 201, r.text
    p = r.json()
    if publish:
        r = client.post(f"/admin/products/{p['id']}/images", headers=ADMIN,
                        files=[("files", ("s.jpg", image_bytes(), "image/jpeg"))])
        assert r.status_code == 201, r.text
        assert client.post(f"/admin/products/{p['id']}/approve", headers=ADMIN).status_code == 200
        r = client.post(f"/admin/products/{p['id']}/publish", headers=ADMIN)
        assert r.status_code == 200, r.text
        p = r.json()
    return p


def location(client, code="SHOP", kind="shop", name=None):
    r = client.post("/admin/inventory/locations", json={"code": code, "name": name or code.title(), "kind": kind}, headers=ADMIN)
    assert r.status_code == 201, r.text
    return r.json()


def move(client, loc, sku, kind, qty, headers=ADMIN, k=None, base="/admin", **extra):
    body = {"location_id": loc["id"], "sku": sku, "kind": kind, "quantity": qty, "idempotency_key": k or key(), **extra}
    return client.post(f"{base}/inventory/movements", json=body, headers=headers)


def receive(client, loc, sku, qty):
    r = move(client, loc, sku, "receipt", qty)
    assert r.status_code == 201, r.text
    return r.json()


def on_hand(db, loc, product_id, variant_id=None):
    db.expire_all()
    b = db.scalar(select(InventoryBalance).where(
        InventoryBalance.location_id == loc["id"], InventoryBalance.product_id == product_id,
        InventoryBalance.variant_id.is_(None) if variant_id is None else InventoryBalance.variant_id == variant_id))
    return None if b is None else (b.on_hand, b.in_transit)


def state(client, slug):
    r = client.get(f"/products/{slug}")
    assert r.status_code == 200, r.text
    return r.json()["availability_state"]


def assign(client, loc, *user_ids):
    r = client.put(f"/admin/inventory/locations/{loc['id']}/workers", json={"user_ids": list(user_ids)}, headers=ADMIN)
    assert r.status_code == 200, r.text
    return r.json()


def user_id(db, uid):
    return db.scalar(select(User.id).where(User.firebase_uid == uid))


# ---------------- database invariants ----------------
def test_database_constraints(client, world, db):
    p = make_product(client, world, "Constraint Saree", publish=False)
    loc = location(client)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO inventory_balances (location_id, product_id, on_hand) VALUES (:l, :p, 1)"),
                     {"l": loc["id"], "p": p["id"]})
    for sql, exc in (
        # one row per item and location
        ("INSERT INTO inventory_balances (location_id, product_id, on_hand) VALUES (:l, :p, 1)", IntegrityError),
        ("UPDATE inventory_balances SET on_hand = -1", IntegrityError),
        # sign must match the kind
        ("INSERT INTO stock_movements (kind, location_id, product_id, quantity, balance_after) VALUES ('sale_retail', :l, :p, 2, 0)", IntegrityError),
        ("INSERT INTO stock_movements (kind, location_id, product_id, quantity, balance_after) VALUES ('receipt', :l, :p, -2, 0)", IntegrityError),
        # transfer movements need a transfer
        ("INSERT INTO stock_movements (kind, location_id, product_id, quantity, balance_after) VALUES ('transfer_in', :l, :p, 2, 2)", IntegrityError),
        ("INSERT INTO locations (code, name, kind) VALUES ('X1', 'Bad', 'garage')", IntegrityError),
    ):
        with pytest.raises(exc):
            with engine.begin() as conn:
                conn.execute(text(sql), {"l": loc["id"], "p": p["id"]})


def test_ledger_is_append_only(client, world):
    p = make_product(client, world, "Ledger Saree", publish=False)
    loc = location(client)
    receive(client, loc, p["sku"], 2)
    for sql in ("UPDATE stock_movements SET quantity = 5", "DELETE FROM stock_movements"):
        with pytest.raises(DBAPIError, match="append-only"):
            with engine.begin() as conn:
                conn.execute(text(sql))


def test_variant_must_belong_to_product(client, world):
    a = make_product(client, world, "Variant Owner", publish=False, variants=[{"name": "Red", "sku": "VAR-RED-1"}])
    b = make_product(client, world, "Other Saree", publish=False)
    loc = location(client)
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO inventory_balances (location_id, product_id, variant_id) VALUES (:l, :p, :v)"),
                         {"l": loc["id"], "p": b["id"], "v": a["variants"][0]["id"]})


# ---------------- movements, negative stock, idempotency ----------------
def test_receipt_sale_and_negative_stock_rejected(client, world, db):
    p = make_product(client, world, "Stock Saree", publish=False)
    loc = location(client)
    out = receive(client, loc, p["sku"].lower(), 3)  # SKU lookup is case-insensitive
    assert out["replayed"] is False and out["movements"][0]["balance_after"] == 3
    assert move(client, loc, p["sku"], "sale_retail", 2).status_code == 201
    r = move(client, loc, p["sku"], "sale_retail", 2)
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert on_hand(db, loc, p["id"]) == (1, 0)
    r = move(client, loc, p["sku"], "adjustment", -1, reason="Recount found one missing")
    assert r.status_code == 201 and r.json()["movements"][0]["quantity"] == -1
    assert on_hand(db, loc, p["id"]) == (0, 0)
    # damage and adjustments need a reason; unknown SKUs are rejected
    assert move(client, loc, p["sku"], "damage", 1).status_code == 422
    r = move(client, loc, "NOPE-123", "receipt", 1)
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_sku"


def test_idempotent_retry_returns_original(client, world, db):
    p = make_product(client, world, "Retry Saree", publish=False)
    loc = location(client)
    k = key()
    first = move(client, loc, p["sku"], "receipt", 4, k=k)
    again = move(client, loc, p["sku"], "receipt", 4, k=k)
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["replayed"] is True
    assert again.json()["movements"][0]["id"] == first.json()["movements"][0]["id"]
    assert on_hand(db, loc, p["id"]) == (4, 0)
    # same key, different request
    r = move(client, loc, p["sku"], "receipt", 5, k=k)
    assert r.status_code == 409 and r.json()["error"]["code"] == "idempotency_conflict"


def test_product_with_variants_needs_variant_sku(client, world, db):
    p = make_product(client, world, "Two Blouses", publish=False,
                     variants=[{"name": "Stitched", "sku": "TWO-STB"}, {"name": "Unstitched", "sku": "TWO-UNB"}])
    loc = location(client)
    r = move(client, loc, p["sku"], "receipt", 1)
    assert r.status_code == 422 and "TWO-STB" in r.json()["error"]["message"]
    receive(client, loc, "two-unb", 2)
    assert on_hand(db, loc, p["id"], p["variants"][1]["id"]) == (2, 0)


def _actor(db, uid) -> CurrentUser:
    user = db.scalar(select(User).where(User.firebase_uid == uid))
    return CurrentUser(user=user, token=VerifiedToken(uid=uid, email=None, email_verified=False, second_factor="phone", claims={}))


def _race(world_db_ids, sellers: int, stock: int, client, world):
    p = make_product(client, world, f"Race Saree {stock}", publish=False)
    loc = location(client, code=f"R{stock}")
    receive(client, loc, p["sku"], stock)
    barrier = threading.Barrier(sellers)
    results = []

    def sell():
        with SessionLocal() as s:
            actor = _actor(s, "admin")
            data = WorkerMovementIn(location_id=loc["id"], sku=p["sku"], kind="sale_retail", quantity=1, idempotency_key=key())
            barrier.wait()
            try:
                inv.record_movement(s, data, actor, None, as_worker=False)
                results.append("ok")
            except Exception as exc:  # noqa: BLE001
                results.append(getattr(exc, "code", repr(exc)))

    threads = [threading.Thread(target=sell) for _ in range(sellers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return p, loc, results


def test_concurrent_sales_of_last_unit(client, world, db):
    p, loc, results = _race(None, 2, 1, client, world)
    assert sorted(results) == ["insufficient_stock", "ok"]
    assert on_hand(db, loc, p["id"]) == (0, 0)
    assert db.scalar(select(text("count(*)")).select_from(StockMovement).where(StockMovement.kind == "sale_retail")) == 1


def test_many_concurrent_sales_never_oversell(client, world, db):
    p, loc, results = _race(None, 8, 5, client, world)
    assert results.count("ok") == 5 and results.count("insufficient_stock") == 3
    assert on_hand(db, loc, p["id"]) == (0, 0)


def test_concurrent_retries_with_same_key_apply_once(client, world, db):
    p = make_product(client, world, "Double Tap", publish=False)
    loc = location(client)
    receive(client, loc, p["sku"], 5)
    k, barrier, results = key(), threading.Barrier(4), []

    def sell():
        with SessionLocal() as s:
            data = WorkerMovementIn(location_id=loc["id"], sku=p["sku"], kind="sale_retail", quantity=1, idempotency_key=k)
            barrier.wait()
            _, replayed = inv.record_movement(s, data, _actor(s, "admin"), None, as_worker=False)
            results.append(replayed)

    threads = [threading.Thread(target=sell) for _ in range(4)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    assert sorted(results) == [False, True, True, True]
    assert on_hand(db, loc, p["id"]) == (4, 0)


# ---------------- bulk sale ----------------
def test_bulk_sale_all_or_nothing(client, world, db):
    a = make_product(client, world, "Bulk A", publish=False)
    b = make_product(client, world, "Bulk B", publish=False, price="21000.00")
    loc = location(client, "WH", "warehouse")
    receive(client, loc, a["sku"], 20)
    receive(client, loc, b["sku"], 5)
    body = {"location_id": loc["id"], "reference": "INV-42", "idempotency_key": key(),
            "lines": [{"sku": a["sku"], "quantity": 15}, {"sku": b["sku"], "quantity": 6}]}
    r = client.post("/admin/inventory/bulk-sale", json=body, headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["details"][0]["sku"] == b["sku"]
    assert on_hand(db, loc, a["id"]) == (20, 0)  # nothing applied
    body["lines"][1]["quantity"] = 5
    r = client.post("/admin/inventory/bulk-sale", json=body, headers=ADMIN)
    assert r.status_code == 201, r.text
    assert [m["kind"] for m in r.json()["movements"]] == ["sale_bulk", "sale_bulk"]
    assert client.post("/admin/inventory/bulk-sale", json=body, headers=ADMIN).json()["replayed"] is True
    assert on_hand(db, loc, a["id"]) == (5, 0) and on_hand(db, loc, b["id"]) == (0, 0)
    dup = {**body, "idempotency_key": key(), "lines": [{"sku": a["sku"], "quantity": 1}, {"sku": a["sku"].lower(), "quantity": 1}]}
    assert client.post("/admin/inventory/bulk-sale", json=dup, headers=ADMIN).status_code == 422


# ---------------- transfers ----------------
def test_transfer_lifecycle_and_in_transit_not_available(client, world, db):
    p = make_product(client, world, "Travelling Saree")
    shop, wh = location(client), location(client, "WH", "warehouse")
    receive(client, wh, p["sku"], 3)
    assert state(client, p["slug"]) == "available"
    r = client.post("/admin/inventory/transfers", headers=ADMIN, json={
        "from_location_id": wh["id"], "to_location_id": shop["id"], "items": [{"sku": p["sku"], "quantity": 3}],
        "idempotency_key": key()})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "draft" and t["reference"].startswith("TR-")
    assert on_hand(db, wh, p["id"]) == (3, 0)  # a draft moves nothing

    r = client.post(f"/admin/inventory/transfers/{t['id']}/dispatch", headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "dispatched"
    assert on_hand(db, wh, p["id"]) == (0, 0) and on_hand(db, shop, p["id"]) == (0, 3)
    assert state(client, p["slug"]) == "confirm"  # in transit: available nowhere
    # retried dispatch does not deduct twice; cancelling after dispatch is refused
    assert client.post(f"/admin/inventory/transfers/{t['id']}/dispatch", headers=ADMIN).status_code == 200
    assert on_hand(db, wh, p["id"]) == (0, 0)
    r = client.post(f"/admin/inventory/transfers/{t['id']}/cancel", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_transition"

    r = client.post(f"/admin/inventory/transfers/{t['id']}/receive", headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "received"
    assert on_hand(db, shop, p["id"]) == (3, 0)
    assert client.post(f"/admin/inventory/transfers/{t['id']}/receive", headers=ADMIN).status_code == 200
    assert on_hand(db, shop, p["id"]) == (3, 0)
    assert state(client, p["slug"]) == "available"
    kinds = [m["kind"] for m in client.get(f"/admin/inventory/movements?transfer_id={t['id']}", headers=ADMIN).json()["items"]]
    assert sorted(kinds) == ["transfer_in", "transfer_out"]


def test_transfer_dispatch_needs_stock_and_cancel_rules(client, world, db):
    p = make_product(client, world, "Short Saree", publish=False)
    shop, wh = location(client), location(client, "WH", "warehouse")
    receive(client, wh, p["sku"], 1)
    t = client.post("/admin/inventory/transfers", headers=ADMIN, json={
        "from_location_id": wh["id"], "to_location_id": shop["id"], "items": [{"sku": p["sku"], "quantity": 2}]}).json()
    r = client.post(f"/admin/inventory/transfers/{t['id']}/dispatch", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert client.get(f"/admin/inventory/transfers/{t['id']}", headers=ADMIN).json()["status"] == "draft"
    r = client.put(f"/admin/inventory/transfers/{t['id']}", headers=ADMIN, json={"items": [{"sku": p["sku"], "quantity": 1}]})
    assert r.status_code == 200 and r.json()["total_units"] == 1
    r = client.post(f"/admin/inventory/transfers/{t['id']}/cancel", headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.post(f"/admin/inventory/transfers/{t['id']}/dispatch", headers=ADMIN).status_code == 409
    assert on_hand(db, wh, p["id"]) == (1, 0)
    bad = client.post("/admin/inventory/transfers", headers=ADMIN, json={
        "from_location_id": wh["id"], "to_location_id": wh["id"], "items": [{"sku": p["sku"], "quantity": 1}]})
    assert bad.status_code == 422


# ---------------- opening counts ----------------
def test_opening_count_preview_and_confirm(client, world, db):
    a = make_product(client, world, "Count A", publish=False)
    b = make_product(client, world, "Count B", publish=False, price="21000.00")
    loc = location(client)
    receive(client, loc, a["sku"], 5)
    lines = [{"sku": a["sku"], "counted": 3}, {"sku": b["sku"], "counted": 0}, {"sku": "MISSING-1", "counted": 1}]
    r = client.post("/admin/inventory/counts/preview", headers=ADMIN, json={"location_id": loc["id"], "lines": lines})
    assert r.status_code == 200
    prev = r.json()
    assert prev["ok"] is False
    assert [(ln["current_on_hand"], ln["difference"], ln["has_record"]) for ln in prev["lines"][:2]] == [(5, -2, True), (0, 0, False)]
    assert prev["lines"][2]["error"] == "Unknown SKU"
    assert on_hand(db, loc, a["id"]) == (5, 0)  # preview saves nothing

    good = [{**ln, "expected_on_hand": p["current_on_hand"]} for ln, p in zip(lines[:2], prev["lines"][:2])]
    body = {"location_id": loc["id"], "lines": good, "idempotency_key": key()}
    receive(client, loc, a["sku"], 1)  # stock moved after the preview
    r = client.post("/admin/inventory/counts/confirm", headers=ADMIN, json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "stock_changed"
    body["lines"][0]["expected_on_hand"] = 6
    r = client.post("/admin/inventory/counts/confirm", headers=ADMIN, json=body)
    assert r.status_code == 201, r.text
    assert [(m["kind"], m["quantity"], m["balance_after"]) for m in r.json()["movements"]] == [
        ("opening_count", -3, 3), ("opening_count", 0, 0)]
    assert on_hand(db, loc, a["id"]) == (3, 0) and on_hand(db, loc, b["id"]) == (0, 0)
    assert client.post("/admin/inventory/counts/confirm", headers=ADMIN, json=body).json()["replayed"] is True


# ---------------- CSV import ----------------
def _upload(client, path, csv_text, **form):
    return client.post(f"/admin/inventory/import/{path}", headers=ADMIN, data=form,
                       files={"file": ("stock.csv", csv_text.encode(), "text/csv")})


def test_csv_preview_reports_errors_and_confirm_is_atomic(client, world, db):
    a = make_product(client, world, "Csv A", publish=False)
    b = make_product(client, world, "Csv B", publish=False, price="21000.00")
    shop, wh = location(client), location(client, "WH", "warehouse")
    bad_csv = (f"SKU,Location_Code,Quantity\n{a['sku']},SHOP,4\n{a['sku']},shop,2\nNOPE-1,SHOP,1\n"
               f"{b['sku']},GARAGE,1\n{b['sku']},WH,two\n{b['sku']},WH,-1\n")
    r = _upload(client, "preview", bad_csv, mode="count")
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert r.json()["ok"] is False and r.json()["error_rows"] == 5
    assert rows[0]["errors"] == [] and rows[0]["new_on_hand"] == 4
    assert "Duplicate" in rows[1]["errors"][0]
    assert rows[2]["errors"] == ["Unknown SKU"]
    assert "Unknown location" in rows[3]["errors"][0]
    assert "whole number" in rows[4]["errors"][0] and rows[5]["errors"]
    r = _upload(client, "confirm", bad_csv, mode="count", preview_token=r.json()["preview_token"], idempotency_key=key())
    assert r.status_code == 422
    assert on_hand(db, shop, a["id"]) is None  # nothing applied

    good_csv = f"sku,location_code,quantity\n{a['sku']},SHOP,4\n{b['sku']},WH,2\n{a['sku']},WH,0\n"
    tok = _upload(client, "preview", good_csv, mode="count").json()["preview_token"]
    k = key()
    receive(client, wh, b["sku"], 1)  # stock moved after preview -> stale token
    r = _upload(client, "confirm", good_csv, mode="count", preview_token=tok, idempotency_key=k)
    assert r.status_code == 409 and r.json()["error"]["code"] == "stock_changed"
    tok = _upload(client, "preview", good_csv, mode="count").json()["preview_token"]
    r = _upload(client, "confirm", good_csv, mode="count", preview_token=tok, idempotency_key=k)
    assert r.status_code == 201 and r.json() == {"applied_rows": 3, "replayed": False}
    assert on_hand(db, shop, a["id"]) == (4, 0) and on_hand(db, wh, b["id"]) == (2, 0) and on_hand(db, wh, a["id"]) == (0, 0)
    r = _upload(client, "confirm", good_csv, mode="count", preview_token=tok, idempotency_key=k)
    assert r.status_code == 200 and r.json()["replayed"] is True

    receipt_csv = f"sku,location_code,quantity\n{a['sku']},SHOP,2\n"
    tok = _upload(client, "preview", receipt_csv, mode="receipt").json()["preview_token"]
    assert _upload(client, "confirm", receipt_csv, mode="receipt", preview_token=tok, idempotency_key=key()).status_code == 201
    assert on_hand(db, shop, a["id"]) == (6, 0)
    assert _upload(client, "preview", "name,qty\nx,1\n").status_code == 422


# ---------------- authorization ----------------
def test_worker_location_restrictions(client, world, db):
    p = make_product(client, world, "Worker Saree", publish=False)
    shop, wh = location(client), location(client, "WH", "warehouse")
    assign(client, shop, user_id(db, "worker"))
    receive(client, shop, p["sku"], 2)
    receive(client, wh, p["sku"], 2)

    mine = client.get("/worker/inventory/locations", headers=WORKER).json()
    assert [l["code"] for l in mine] == ["SHOP"] and mine[0]["is_current"] is False
    assert client.put("/worker/inventory/current-location", json={"location_id": shop["id"]}, headers=WORKER).status_code == 200
    assert client.get("/worker/inventory/locations", headers=WORKER).json()[0]["is_current"] is True
    assert client.put("/worker/inventory/current-location", json={"location_id": wh["id"]}, headers=WORKER).status_code == 403

    for kind in ("receipt", "sale_retail"):
        assert move(client, shop, p["sku"], kind, 1, headers=WORKER, base="/worker").status_code == 201
    assert move(client, shop, p["sku"], "damage", 1, headers=WORKER, base="/worker", reason="Torn pallu").status_code == 201
    r = move(client, wh, p["sku"], "sale_retail", 1, headers=WORKER, base="/worker")
    assert r.status_code == 403 and r.json()["error"]["code"] == "location_not_assigned"
    assert move(client, shop, p["sku"], "adjustment", 1, headers=WORKER, base="/worker", reason="x" * 5).status_code == 422
    assert move(client, shop, p["sku"], "sale_retail", 1, headers=WORKER2, base="/worker").status_code == 403
    # workers see only their own movements and their own locations' stock
    assert len(client.get("/worker/inventory/movements", headers=WORKER).json()["items"]) == 3
    assert client.get("/worker/inventory/movements", headers=WORKER2).json()["items"] == []
    found = client.get(f"/worker/inventory/items?q={p['sku']}", headers=WORKER).json()
    assert [l["code"] for l in found[0]["locations"]] == ["SHOP"]
    # workers and guests can't use admin inventory routes
    for path in ("/admin/inventory/locations", "/admin/inventory/balances", "/admin/inventory/movements"):
        assert client.get(path, headers=WORKER).status_code == 403
        assert client.get(path).status_code == 401
    assert client.get("/worker/inventory/locations").status_code == 401
    assert client.get("/worker/inventory/locations", headers=ADMIN).status_code == 403  # admin-only user is not a worker
    # admins need MFA
    assert client.get("/admin/inventory/locations", headers=auth("admin")).status_code == 403


def test_locations_admin_and_audit(client, world, db):
    shop = location(client)
    assert client.post("/admin/inventory/locations", json={"code": "shop", "name": "Dup", "kind": "shop"},
                       headers=ADMIN).status_code == 409
    p = make_product(client, world, "Audit Saree", publish=False)
    receive(client, shop, p["sku"], 1)
    r = client.patch(f"/admin/inventory/locations/{shop['id']}", json={"is_active": False}, headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "location_has_stock"
    move(client, shop, p["sku"], "sale_retail", 1)
    r = client.patch(f"/admin/inventory/locations/{shop['id']}", json={"is_active": False}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["is_active"] is False
    r = move(client, shop, p["sku"], "receipt", 1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "location_inactive"
    assert client.put(f"/admin/inventory/locations/{shop['id']}/workers", json={"user_ids": [user_id(db, "admin")]},
                      headers=ADMIN).status_code == 422
    actions = {a["action"] for a in client.get("/admin/audit-logs?action=inventory", headers=ADMIN).json()["items"]}
    assert {"inventory.location.create", "inventory.movement.receipt", "inventory.movement.sale_retail",
            "inventory.location.update"} <= actions
    # a saree with stock history can't be deleted permanently
    assert client.post(f"/admin/products/{p['id']}/archive", headers=ADMIN).status_code == 200
    r = client.delete(f"/admin/products/{p['id']}?permanent=true", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "has_stock_history"


def test_admin_balances_and_movement_filters(client, world):
    a = make_product(client, world, "Filter A", publish=False)
    b = make_product(client, world, "Filter B", publish=False, price="21000.00")
    shop, wh = location(client), location(client, "WH", "warehouse")
    receive(client, shop, a["sku"], 1)
    receive(client, wh, a["sku"], 1)
    receive(client, wh, b["sku"], 9)
    page = client.get("/admin/inventory/balances", headers=ADMIN).json()
    assert page["total"] == 2
    row = next(i for i in page["items"] if i["item"]["sku"] == a["sku"])
    assert row["total_on_hand"] == 2 and {l["code"] for l in row["locations"]} == {"SHOP", "WH"}
    low = client.get("/admin/inventory/balances?low_stock=true", headers=ADMIN).json()["items"]
    assert [i["item"]["sku"] for i in low] == [a["sku"]]
    assert client.get(f"/admin/inventory/balances?location_id={shop['id']}", headers=ADMIN).json()["total"] == 1
    assert client.get(f"/admin/inventory/balances?q={b['sku']}", headers=ADMIN).json()["total"] == 1
    mv = client.get(f"/admin/inventory/movements?location_id={wh['id']}&kind=receipt", headers=ADMIN).json()
    assert mv["total"] == 2
    assert client.get(f"/admin/inventory/movements?q={b['sku']}&page_size=1", headers=ADMIN).json()["pages"] == 1
    assert client.get("/admin/inventory/items?q=Filter", headers=ADMIN).json()[0]["item"]["sku"] in (a["sku"], b["sku"])


# ---------------- public availability ----------------
def _variant(name, sku, avail="in_stock"):
    return {"name": name, "sku": sku, "availability": avail}


def test_derived_states_match_sql_and_python(client, world, db):
    shop, wh = location(client), location(client, "WH", "warehouse")
    made = {}

    def mk(name, **kw):
        made[name] = make_product(client, world, name, price=f"{20000 + len(made)}.00", **kw)
        return made[name]

    mk("Uncounted")
    receive(client, shop, mk("Counted Zero")["sku"], 1)
    move(client, shop, made["Counted Zero"]["sku"], "sale_retail", 1)
    receive(client, shop, mk("One Left")["sku"], 1)
    receive(client, shop, mk("Two Split")["sku"], 1)
    receive(client, wh, made["Two Split"]["sku"], 1)
    receive(client, shop, mk("Plenty")["sku"], 3)
    receive(client, shop, mk("Made To Order", availability_="made_to_order")["sku"], 5)
    receive(client, shop, mk("Marked Sold", availability_="out_of_stock")["sku"], 5)
    mk("Var Uncounted", variants=[_variant("A", "VU-A")])
    receive(client, shop, mk("Var Zero", variants=[_variant("A", "VZ-A")])["variants"][0]["sku"], 1)
    move(client, shop, "VZ-A", "sale_retail", 1)
    receive(client, shop, mk("Var Zero Mto", variants=[_variant("A", "VM-A"), _variant("B", "VM-B", "made_to_order")])["variants"][0]["sku"], 1)
    move(client, shop, "VM-A", "sale_retail", 1)
    mk("Var Limited", variants=[_variant("A", "VL-A"), _variant("B", "VL-B")])
    receive(client, shop, "VL-A", 1)
    receive(client, shop, "VL-B", 1)
    move(client, shop, "VL-B", "sale_retail", 1)
    mk("Var Plenty", variants=[_variant("A", "VP-A"), _variant("B", "VP-B")])
    receive(client, shop, "VP-A", 2)
    receive(client, shop, "VP-B", 2)
    receive(client, shop, mk("Var Oos", variants=[_variant("A", "VO-A", "out_of_stock")])["variants"][0]["sku"], 3)
    receive(client, wh, mk("In Transit")["sku"], 1)
    t = client.post("/admin/inventory/transfers", headers=ADMIN, json={
        "from_location_id": wh["id"], "to_location_id": shop["id"], "items": [{"sku": made["In Transit"]["sku"], "quantity": 1}]}).json()
    client.post(f"/admin/inventory/transfers/{t['id']}/dispatch", headers=ADMIN)

    expected = {
        "Uncounted": "confirm", "Counted Zero": "sold_out", "One Left": "limited", "Two Split": "limited",
        "Plenty": "available", "Made To Order": "confirm", "Marked Sold": "sold_out", "Var Uncounted": "confirm",
        "Var Zero": "sold_out", "Var Zero Mto": "confirm", "Var Limited": "limited", "Var Plenty": "available",
        "Var Oos": "sold_out", "In Transit": "confirm",
    }
    api = {n: state(client, p["slug"]) for n, p in made.items()}
    assert api == expected
    sql = availability.sql_states(db, [p["id"] for p in made.values()])
    assert {n: sql[p["id"]] for n, p in made.items()} == expected
    detail = client.get(f"/products/{made['Var Zero Mto']['slug']}").json()
    assert [v["availability_state"] for v in detail["variants"]] == ["sold_out", "confirm"]
    assert detail["limited_availability"] is False
    assert client.get(f"/products/{made['One Left']['slug']}").json()["limited_availability"] is True
    cards = {c["slug"]: c["availability_state"] for c in client.get("/products?page_size=60").json()["items"]}
    assert cards[made["Plenty"]["slug"]] == "available"


def _contains_forbidden(obj) -> set:
    found = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_PUBLIC_KEYS:
                found.add(k)
            found |= _contains_forbidden(v)
    elif isinstance(obj, list):
        for v in obj:
            found |= _contains_forbidden(v)
    return found


def test_public_api_never_exposes_counts(client, world):
    p = make_product(client, world, "Secret Count", variants=[_variant("A", "SC-A")])
    loc = location(client)
    receive(client, loc, "SC-A", 17)
    for path in ("/products", f"/products/{p['slug']}", f"/products/{p['slug']}/related", "/search?q=Secret",
                 "/products/suggest?q=Secret"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert _contains_forbidden(r.json()) == set(), path


def test_sold_out_policies(client, world, db, monkeypatch):
    loc = location(client)
    sold = make_product(client, world, "Gone Saree")
    receive(client, loc, sold["sku"], 1)
    move(client, loc, sold["sku"], "sale_retail", 1)
    newer = make_product(client, world, "Fresh Saree", price="21000.00")
    receive(client, loc, newer["sku"], 3)
    db.execute(text("UPDATE products SET published_at = now() + interval '1 hour', media_published_at = now() + interval '1 hour' WHERE id = :i"),
               {"i": sold["id"]})
    db.commit()

    def ids(**params):
        return [i["id"] for i in client.get("/products", params=params).json()["items"]]

    settings = get_settings()
    monkeypatch.setattr(settings, "sold_out_policy", "show")
    assert ids(sort="newest") == [sold["id"], newer["id"]]
    monkeypatch.setattr(settings, "sold_out_policy", "demote")
    assert ids(sort="newest") == [newer["id"], sold["id"]]
    monkeypatch.setattr(settings, "sold_out_policy", "hide")
    assert ids(sort="newest") == [newer["id"]]
    assert client.get("/products").json()["total"] == 1
    assert [i["id"] for i in client.get("/search", params={"q": "Saree"}).json()["items"]] == [newer["id"]]
    assert sold["id"] not in [r["id"] for r in client.get(f"/products/{newer['slug']}/related").json()]
    assert state(client, sold["slug"]) == "sold_out"  # the product page itself stays reachable
    monkeypatch.setattr(settings, "sold_out_policy", "nonsense")
    assert availability.get_sold_out_policy(db) == "show"


def test_stock_changes_never_change_freshness(client, world, db):
    p = make_product(client, world, "Fresh Stock")
    before = client.get(f"/products/{p['slug']}").json()
    loc = location(client)
    receive(client, loc, p["sku"], 3)
    move(client, loc, p["sku"], "sale_retail", 3)
    client.post("/admin/inventory/counts/confirm", headers=ADMIN, json={
        "location_id": loc["id"], "lines": [{"sku": p["sku"], "counted": 2}], "idempotency_key": key()})
    after = client.get(f"/products/{p['slug']}").json()
    assert (after["published_at"], after["media_published_at"]) == (before["published_at"], before["media_published_at"])


# ---------------- migration ----------------
def test_migration_round_trip_with_existing_rows(client, world, db):
    p = make_product(client, world, "Migrated Saree", publish=False, variants=[_variant("A", "MIG-A")])
    loc = location(client)
    receive(client, loc, "MIG-A", 2)
    db.close()
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    previous = ScriptDirectory.from_config(cfg).get_revision("0005_inventory").down_revision
    try:
        command.downgrade(cfg, previous)
        with engine.connect() as conn:
            tables = set(conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")).scalars())
            assert "stock_movements" not in tables and "locations" not in tables
            assert conn.execute(text("SELECT name FROM products WHERE id = :i"), {"i": p["id"]}).scalar() == "Migrated Saree"
            assert conn.execute(text("SELECT count(*) FROM product_variants")).scalar() == 1
        command.upgrade(cfg, "0005_inventory")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM inventory_balances")).scalar() == 0  # never invented
            assert conn.execute(text("SELECT count(*) FROM products")).scalar() == 1
    finally:
        command.upgrade(cfg, "head")
    loc = location(client, "SHOP2")
    receive(client, loc, "MIG-A", 1)


def test_sold_out_policy_follows_admin_setting(client, db, world):
    """The admin-editable site setting drives the storefront policy (integration of settings + inventory)."""
    from app.services.availability import get_sold_out_policy
    from tests.conftest import ADMIN

    assert get_sold_out_policy(db).value == "show"
    r = client.patch("/admin/settings", headers=ADMIN, json={"sold_out_policy": "hide"})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert get_sold_out_policy(db).value == "hide"
