from tests.conftest import ADMIN, WORKER, image_bytes, product_payload
from tests.test_workflow import upload, worker_draft


def admin_product(client, world, publish=False, **kw):
    p = client.post("/admin/products", json=product_payload(world, **kw), headers=ADMIN).json()
    upload(client, f"/admin/products/{p['id']}/images", ADMIN)
    if publish:
        client.post(f"/admin/products/{p['id']}/approve", headers=ADMIN)
        client.post(f"/admin/products/{p['id']}/publish", headers=ADMIN)
    return client.get(f"/admin/products/{p['id']}", headers=ADMIN).json()


# ---------- uploads ----------
def test_rejects_wrong_type(client, world):
    p = worker_draft(client, world)
    r = upload(client, f"/worker/submissions/{p['id']}/images", WORKER, name="notes.txt", data=b"hello", ctype="text/plain")
    assert r.status_code == 415


def test_rejects_disguised_file(client, world):
    p = worker_draft(client, world)
    r = upload(client, f"/worker/submissions/{p['id']}/images", WORKER, name="evil.jpg", data=b"<?php system($_GET['x']); ?>")
    assert r.status_code == 422 and r.json()["error"]["code"] == "corrupt_image"


def test_rejects_oversized_file(client, world):
    p = worker_draft(client, world)
    big = b"\xff\xd8\xff" + b"0" * (8 * 1024 * 1024 + 10)
    r = upload(client, f"/worker/submissions/{p['id']}/images", WORKER, data=big)
    assert r.status_code == 413


def test_rejects_tiny_image(client, world):
    p = worker_draft(client, world)
    r = upload(client, f"/worker/submissions/{p['id']}/images", WORKER, data=image_bytes((120, 120)))
    assert r.status_code == 422 and r.json()["error"]["code"] == "image_too_small"


def test_malicious_filename_is_neutralised(client, world):
    p = worker_draft(client, world)
    r = upload(client, f"/worker/submissions/{p['id']}/images", WORKER, name="../../etc/pass<wd>.png",
               data=image_bytes(fmt="PNG"), ctype="image/png")
    assert r.status_code == 201
    img = r.json()["images"][0]
    assert img["original_filename"] == "pass_wd_.png"
    assert "/media/" in img["url"] and ".." not in img["url"]


def test_duplicate_image_rejected(client, world):
    p = worker_draft(client, world)
    data = image_bytes()
    assert upload(client, f"/worker/submissions/{p['id']}/images", WORKER, data=data).status_code == 201
    r = upload(client, f"/worker/submissions/{p['id']}/images", WORKER, data=data)
    assert r.status_code == 409 and r.json()["error"]["code"] == "duplicate_image"


def test_media_privacy(client, world):
    p = admin_product(client, world)
    img = p["images"][0]
    key = img["url"].split("?")[0]
    assert client.get(key).status_code == 404  # draft: no anonymous access
    assert client.get(img["url"]).status_code == 200  # signed URL works
    assert client.get(key + "?exp=9999999999&sig=forged").status_code == 404
    assert client.get("/media/..%2F..%2Fetc%2Fpasswd").status_code == 404
    client.post(f"/admin/products/{p['id']}/approve", headers=ADMIN)
    client.post(f"/admin/products/{p['id']}/publish", headers=ADMIN)
    r = client.get(key)
    assert r.status_code == 200 and r.headers["cache-control"].startswith("public")


def test_last_public_image_protected(client, world):
    p = admin_product(client, world, publish=True)
    r = client.delete(f"/admin/images/{p['images'][0]['id']}", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "last_public_image"


def test_reorder_and_hide_image(client, world):
    p = admin_product(client, world)
    upload(client, f"/admin/products/{p['id']}/images", ADMIN, data=image_bytes(color=(10, 80, 60)))
    ids = [i["id"] for i in client.get(f"/admin/products/{p['id']}", headers=ADMIN).json()["images"]]
    r = client.put(f"/admin/products/{p['id']}/images/order", json={"image_ids": ids[::-1]}, headers=ADMIN)
    assert [i["id"] for i in r.json()["images"]] == ids[::-1]
    r = client.patch(f"/admin/images/{ids[0]}", json={"status": "rejected", "alt_text": "Hidden"}, headers=ADMIN)
    assert r.json()["status"] == "rejected"
    assert client.patch(f"/worker/images/{ids[0]}", json={"status": "approved"}, headers=WORKER).status_code == 404


# ---------- AI ----------
def test_ai_preview_needs_approval_before_it_is_public(client, world):
    p = admin_product(client, world, publish=True)
    src = p["images"][0]["id"]
    r = client.post("/admin/ai/generate", headers=ADMIN, json={"product_id": p["id"], "source_image_id": src, "background": "garden"})
    assert r.status_code == 202
    job = client.get(f"/admin/ai/jobs/{r.json()['id']}", headers=ADMIN).json()
    assert job["status"] == "succeeded", job
    assert "Preserve the saree exactly" in job["prompt"]
    assert job["outputs"][0]["review_status"] == "pending"
    public = client.get(f"/products/{p['slug']}").json()
    assert not any(i["is_ai"] for i in public["images"])

    assert client.post(f"/admin/ai/jobs/{job['id']}/reject", headers=ADMIN, json={"reason": ""}).status_code == 422
    assert client.post(f"/admin/ai/jobs/{job['id']}/approve", headers=ADMIN).status_code == 200
    public = client.get(f"/products/{p['slug']}").json()
    assert [i["is_ai"] for i in public["images"]] == [False, True]
    assert client.get("/products").json()["items"][0]["has_ai_preview"] is True
    assert client.post(f"/admin/ai/jobs/{job['id']}/approve", headers=ADMIN).status_code == 409


def test_ai_rejects_foreign_source_image(client, world):
    a = admin_product(client, world, sku="A-1")
    b = admin_product(client, world, sku="B-1", name="Other saree")
    r = client.post("/admin/ai/generate", headers=ADMIN, json={"product_id": a["id"], "source_image_id": b["images"][0]["id"]})
    assert r.status_code == 422


def test_ai_failure_and_retry(client, world, monkeypatch):
    from app.ai import jobs
    from app.ai.providers.base import ProviderError

    class Broken:
        name = "mock"

        def generate(self, req):
            raise ProviderError("Upstream timeout")

    p = admin_product(client, world)
    monkeypatch.setattr(jobs, "get_provider", lambda: Broken())
    r = client.post("/admin/ai/generate", headers=ADMIN, json={"product_id": p["id"], "source_image_id": p["images"][0]["id"]})
    job = client.get(f"/admin/ai/jobs/{r.json()['id']}", headers=ADMIN).json()
    assert job["status"] == "failed" and job["error_message"] == "Upstream timeout" and job["can_retry"]
    monkeypatch.undo()
    r = client.post(f"/admin/ai/jobs/{job['id']}/retry", headers=ADMIN)
    assert r.status_code == 200
    job = client.get(f"/admin/ai/jobs/{job['id']}", headers=ADMIN).json()
    assert job["status"] == "succeeded" and job["attempts"] == 2


def test_ai_daily_quota(client, world, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_daily_limit_per_user", 1)
    p = admin_product(client, world)
    body = {"product_id": p["id"], "source_image_id": p["images"][0]["id"]}
    assert client.post("/admin/ai/generate", headers=ADMIN, json=body).status_code == 202
    r = client.post("/admin/ai/generate", headers=ADMIN, json=body)
    assert r.status_code == 429 and r.json()["error"]["code"] == "ai_quota_reached"


# ---------- enquiries ----------
def test_enquiry_for_published_saree(client, world):
    p = admin_product(client, world, publish=True)
    r = client.post("/enquiries", json={"channel": "whatsapp", "items": [{"product_id": p["id"]}]})
    assert r.status_code == 201
    assert r.json()["whatsapp_url"].startswith("https://wa.me/")
    r = client.post("/enquiries", json={"name": "Meera", "email": "meera@example.com", "items": [{"product_id": p["id"]}]})
    assert r.status_code == 201
    leads = client.get("/admin/enquiries", headers=ADMIN).json()
    assert leads["total"] == 2
    assert leads["items"][0]["items"][0]["product_sku"] == p["sku"]
    lead_id = leads["items"][0]["id"]
    r = client.patch(f"/admin/enquiries/{lead_id}", headers=ADMIN, json={"status": "contacted", "staff_notes": "Called"})
    assert r.json()["status"] == "contacted" and r.json()["handled_by"]["email"] == "admin@example.com"


def test_enquiry_validation(client, world):
    draft = admin_product(client, world)
    r = client.post("/enquiries", json={"name": "A person", "email": "a@example.com", "items": [{"product_id": draft["id"]}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "unavailable_products"
    r = client.post("/enquiries", json={"name": "No contact", "message": "hi"})
    assert r.status_code == 422


def test_enquiry_honeypot_and_rate_limit(client, world):
    r = client.post("/enquiries", json={"name": "Bot", "email": "b@example.com", "message": "spam", "website": "http://spam"})
    assert r.status_code == 201 and r.json()["id"] == 0
    assert client.get("/admin/enquiries", headers=ADMIN).json()["total"] == 0
    codes = [client.post("/enquiries", json={"name": "Asha", "email": "a@example.com", "message": "hello"}).status_code
             for _ in range(12)]
    assert 429 in codes


def test_newsletter(client, world):
    assert client.post("/newsletter", json={"email": "Reader@Example.com"}).status_code == 201
    assert client.post("/newsletter", json={"email": "reader@example.com"}).status_code == 201
    subs = client.get("/admin/newsletter", headers=ADMIN).json()
    assert [s["email"] for s in subs] == ["reader@example.com"]
    assert client.post("/newsletter", json={"email": "not-an-email"}).status_code == 422


# ---------- public listing ----------
def test_public_filters_and_search(client, world):
    admin_product(client, world, publish=True, sku="P-1", name="Pink Kanjivaram Bridal", price="30000", compare_at_price=None)
    admin_product(client, world, publish=True, sku="P-2", name="Everyday Kanjivaram", price="9000", compare_at_price=None,
                  primary_color_id=world["color2_id"])
    admin_product(client, world, publish=False, sku="P-3", name="Hidden Draft Kanjivaram")
    assert client.get("/products").json()["total"] == 2
    assert client.get("/products?max_price=10000").json()["items"][0]["name"] == "Everyday Kanjivaram"
    assert client.get("/products?color=rani-pink").json()["total"] == 1
    assert [i["name"] for i in client.get("/products?sort=price_asc").json()["items"]] == ["Everyday Kanjivaram", "Pink Kanjivaram Bridal"]
    assert client.get("/search?q=bridal").json()["total"] == 1
    assert client.get("/search?q=mulberry").json()["total"] == 2  # matches material name
    assert client.get("/products?page=2&page_size=1").json()["items"][0]["name"] in {"Everyday Kanjivaram", "Pink Kanjivaram Bridal"}
    facets = client.get("/products/facets").json()
    assert facets["categories"][0]["count"] == 2 and facets["price_max"] == 30000
    cats = client.get("/categories").json()
    assert cats[0]["product_count"] == 2 and cats[0]["cover_url"]
    assert client.get("/products?sort=bogus").status_code == 422
    assert len(client.get("/products/suggest?q=kanji").json()) == 2
