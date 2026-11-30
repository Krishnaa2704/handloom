"""V0.1: What's New / Recently Updated Photos ordering, private stock, last-photo protection."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text, update

from app.models import Product
from tests.conftest import ADMIN, image_bytes, product_payload


def upload(client, pid, color=(194, 24, 91)):
    r = client.post(
        f"/admin/products/{pid}/images",
        headers=ADMIN,
        files=[("files", ("s.jpg", image_bytes(color=color), "image/jpeg"))],
    )
    assert r.status_code == 201, r.text
    return r.json()


def published(client, world, name, **kw):
    r = client.post("/admin/products", json=product_payload(world, name=name, **kw), headers=ADMIN)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    upload(client, pid)
    assert client.post(f"/admin/products/{pid}/approve", headers=ADMIN).status_code == 200
    r = client.post(f"/admin/products/{pid}/publish", headers=ADMIN)
    assert r.status_code == 200, r.text
    return r.json()


def ids(client, **params):
    r = client.get("/products", params=params)
    assert r.status_code == 200, r.text
    return [i["id"] for i in r.json()["items"]]


def backdate(db, pid, minutes):
    """Move a product's timestamps into the past so ordering is deterministic."""
    db.execute(
        update(Product)
        .where(Product.id == pid)
        .values(
            published_at=Product.published_at - text(f"interval '{int(minutes)} minutes'"),
            media_published_at=Product.media_published_at - text(f"interval '{int(minutes)} minutes'"),
        )
    )
    db.commit()


def test_publish_sets_media_time_and_no_photo_update(client, world):
    p = published(client, world, "Saree One")
    detail = client.get(f"/products/{p['slug']}").json()
    assert detail["published_at"] == detail["media_published_at"]
    assert ids(client, sort="newest") == [p["id"]]
    assert ids(client, photos_updated=True) == []


def test_price_stock_description_edits_do_not_reorder(client, world, db):
    a = published(client, world, "Older Saree")
    backdate(db, a["id"], 60)
    b = published(client, world, "Newer Saree")
    before = client.get(f"/products/{a['slug']}").json()

    edit = product_payload(world, name="Older Saree", price="9999.00", compare_at_price=None,
                           stock_quantity=3, description="A completely rewritten description of this saree for testing.")
    assert client.put(f"/admin/products/{a['id']}", json=edit, headers=ADMIN).status_code == 200

    after = client.get(f"/products/{a['slug']}").json()
    assert after["published_at"] == before["published_at"]
    assert after["media_published_at"] == before["media_published_at"]
    for sort in ("newest", "whats_new", "recently_updated"):
        assert ids(client, sort=sort) == [b["id"], a["id"]], sort


def test_new_original_photo_moves_product_to_recently_updated(client, world, db):
    a = published(client, world, "Older Saree")
    backdate(db, a["id"], 60)
    b = published(client, world, "Newer Saree")

    upload(client, a["id"], color=(20, 60, 160))  # admin upload on a live product is approved at once

    assert ids(client, sort="newest") == [b["id"], a["id"]]  # arrival order unchanged
    assert ids(client, sort="recently_updated") == [a["id"], b["id"]]
    assert ids(client, sort="whats_new") == [a["id"], b["id"]]
    assert ids(client, photos_updated=True, sort="recently_updated") == [a["id"]]


def test_reapproving_hidden_photo_bumps_media_time(client, world, db):
    a = published(client, world, "Saree")
    second = upload(client, a["id"], color=(20, 60, 160))["images"][-1]
    backdate(db, a["id"], 60)
    old = client.get(f"/products/{a['slug']}").json()["media_published_at"]

    assert client.patch(f"/admin/images/{second['id']}", json={"status": "rejected"}, headers=ADMIN).status_code == 200
    assert client.get(f"/products/{a['slug']}").json()["media_published_at"] == old  # hiding never bumps
    assert client.patch(f"/admin/images/{second['id']}", json={"status": "approved"}, headers=ADMIN).status_code == 200
    assert client.get(f"/products/{a['slug']}").json()["media_published_at"] > old


def test_cannot_hide_last_approved_photo_of_published_product(client, world):
    a = published(client, world, "Saree")
    only = client.get(f"/admin/products/{a['id']}", headers=ADMIN).json()["images"][0]
    r = client.patch(f"/admin/images/{only['id']}", json={"status": "rejected"}, headers=ADMIN)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "last_public_image"

    second = upload(client, a["id"], color=(20, 60, 160))["images"][-1]
    assert client.patch(f"/admin/images/{only['id']}", json={"status": "rejected"}, headers=ADMIN).status_code == 200
    r = client.patch(f"/admin/images/{second['id']}", json={"status": "rejected"}, headers=ADMIN)
    assert r.status_code == 409


def test_public_detail_hides_exact_stock(client, world):
    # Limited availability comes from recorded stock balances, not the legacy stock_quantity field.
    a = published(client, world, "Few Left", stock_quantity=1)
    b = published(client, world, "Plenty", stock_quantity=40, price="31000.00", compare_at_price=None)
    loc = client.post("/admin/inventory/locations", json={"code": "SHOP", "name": "Shop", "kind": "shop"}, headers=ADMIN).json()
    for p, qty in ((a, 1), (b, 40)):
        r = client.post("/admin/inventory/movements", headers=ADMIN, json={
            "location_id": loc["id"], "sku": p["sku"], "kind": "receipt", "quantity": qty, "idempotency_key": f"fresh-{p['id']}-key"})
        assert r.status_code == 201, r.text
    da = client.get(f"/products/{a['slug']}").json()
    db_ = client.get(f"/products/{b['slug']}").json()
    assert "stock_quantity" not in da and "stock_quantity" not in db_
    assert da["limited_availability"] is True
    assert db_["limited_availability"] is False
    assert all("stock_quantity" not in i for i in client.get("/products").json()["items"])


def test_stable_pagination_with_identical_timestamps(client, world, db):
    made = [published(client, world, f"Saree {i}", price=f"{20000 + i}.00", compare_at_price=None)["id"] for i in range(3)]
    same = datetime.now(timezone.utc) - timedelta(hours=1)
    db.execute(update(Product).values(published_at=same, media_published_at=same))
    db.commit()
    for sort in ("newest", "recently_updated", "whats_new"):
        pages = [ids(client, sort=sort, page=n, page_size=1)[0] for n in (1, 2, 3)]
        assert pages == sorted(made, reverse=True), sort


def test_restore_from_archive_resets_freshness(client, world):
    a = published(client, world, "Saree")
    assert client.post(f"/admin/products/{a['id']}/archive", headers=ADMIN).status_code == 200
    r = client.post(f"/admin/products/{a['id']}/restore", headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["published_at"] is None
