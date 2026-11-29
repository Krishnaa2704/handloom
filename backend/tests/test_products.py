from tests.conftest import ADMIN, product_payload


def test_admin_creates_product_with_generated_sku_and_slug(client, world):
    r = client.post("/admin/products", json=product_payload(world), headers=ADMIN)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["status"] == "draft"
    assert p["sku"].startswith("HL-KS-")
    assert p["slug"] == "rani-pink-kanjivaram-saree"
    assert sorted(p["tags"]) == ["Silk", "Wedding"]
    assert "approve" in p["allowed_actions"]


def test_missing_required_fields(client, world):
    r = client.post("/admin/products", json={"name": "X"}, headers=ADMIN)
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert "name" in fields and "price" in fields


def test_compare_at_must_not_be_below_price(client, world):
    r = client.post("/admin/products", json=product_payload(world, compare_at_price="100"), headers=ADMIN)
    assert r.status_code == 422


def test_invalid_reference(client, world):
    r = client.post("/admin/products", json=product_payload(world, category_id=999), headers=ADMIN)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "category_id"


def test_duplicate_sku_rejected(client, world):
    assert client.post("/admin/products", json=product_payload(world, sku="HL-001"), headers=ADMIN).status_code == 201
    r = client.post("/admin/products", json=product_payload(world, sku="hl-001", name="Another saree"), headers=ADMIN)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_sku"


def test_possible_duplicate_needs_confirmation(client, world):
    assert client.post("/admin/products", json=product_payload(world), headers=ADMIN).status_code == 201
    r = client.post("/admin/products", json=product_payload(world), headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "possible_duplicate"
    r = client.post("/admin/products?allow_duplicate=true", json=product_payload(world), headers=ADMIN)
    assert r.status_code == 201
    assert r.json()["slug"] != "rani-pink-kanjivaram-saree"


def test_update_product_and_variants(client, world):
    p = client.post("/admin/products", json=product_payload(world, sku="HL-VAR"), headers=ADMIN).json()
    body = product_payload(world, sku="HL-VAR", name="Renamed saree",
                           variants=[{"name": "Stitched blouse", "price_override": "27000"}])
    r = client.put(f"/admin/products/{p['id']}", json=body, headers=ADMIN)
    assert r.status_code == 200, r.text
    v = r.json()["variants"]
    assert len(v) == 1 and v[0]["sku"].startswith("HL-VAR-V1")
    body["variants"] = []
    assert client.put(f"/admin/products/{p['id']}", json=body, headers=ADMIN).json()["variants"] == []


def test_archive_then_permanent_delete(client, world):
    p = client.post("/admin/products", json=product_payload(world), headers=ADMIN).json()
    r = client.delete(f"/admin/products/{p['id']}?permanent=true", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "archive_first"
    assert client.delete(f"/admin/products/{p['id']}", headers=ADMIN).status_code == 200
    assert client.get(f"/admin/products/{p['id']}", headers=ADMIN).json()["status"] == "archived"
    assert client.put(f"/admin/products/{p['id']}", json=product_payload(world), headers=ADMIN).status_code == 409
    assert client.delete(f"/admin/products/{p['id']}?permanent=true", headers=ADMIN).status_code == 200
    assert client.get(f"/admin/products/{p['id']}", headers=ADMIN).status_code == 404


def test_catalog_crud_and_in_use_protection(client, world):
    r = client.post("/admin/colors", json={"name": "Peacock Blue", "hex": "#0f6e7a"}, headers=ADMIN)
    assert r.status_code == 201 and r.json()["hex"] == "#0F6E7A"
    assert client.post("/admin/colors", json={"name": "peacock blue", "hex": "#000000"}, headers=ADMIN).status_code == 409
    client.post("/admin/products", json=product_payload(world), headers=ADMIN)
    r = client.delete(f"/admin/categories/{world['category_id']}", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "in_use"
    new = client.post("/admin/materials", json={"name": "Linen"}, headers=ADMIN).json()
    assert client.delete(f"/admin/materials/{new['id']}", headers=ADMIN).status_code == 204
