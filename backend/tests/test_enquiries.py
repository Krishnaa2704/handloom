"""Phase 5: enquiry references, idempotency, wholesale quantities, statuses and quotes."""
import re
from datetime import date, timedelta
from urllib.parse import unquote

from tests.conftest import ADMIN, WORKER
from tests.test_media_ai_enquiries import admin_product

FORM = {"name": "Meera Rao", "email": "meera@example.com"}


def test_reference_is_random_and_shown_in_whatsapp_text(client, world):
    p = admin_product(client, world, publish=True)
    r = client.post("/enquiries", json={"channel": "whatsapp", "items": [{"product_id": p["id"]}]})
    assert r.status_code == 201
    ref = r.json()["reference"]
    assert re.fullmatch(r"HL-[2-9A-HJ-NP-Z]{6}", ref)
    text = unquote(r.json()["whatsapp_url"])
    assert f"Reference: {ref}" in text and p["sku"] in text
    assert "meera" not in text.lower()  # no contact details in the URL


def test_whatsapp_click_is_initiated_and_form_is_new(client, world):
    p = admin_product(client, world, publish=True)
    client.post("/enquiries", json={"channel": "whatsapp", "items": [{"product_id": p["id"]}]})
    client.post("/enquiries", json={**FORM, "items": [{"product_id": p["id"]}]})
    statuses = {e["channel"]: e["status"] for e in client.get("/admin/enquiries", headers=ADMIN).json()["items"]}
    assert statuses == {"whatsapp": "initiated", "form": "new"}
    assert client.get("/admin/dashboard", headers=ADMIN).json()["new_enquiries"] == 2


def test_idempotency_key_prevents_duplicates(client, world):
    p = admin_product(client, world, publish=True)
    body = {**FORM, "items": [{"product_id": p["id"]}], "idempotency_key": "form-abc12345"}
    first = client.post("/enquiries", json=body)
    again = client.post("/enquiries", json=body)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["reference"] == again.json()["reference"]
    assert client.get("/admin/enquiries", headers=ADMIN).json()["total"] == 1


def test_idempotent_retry_does_not_use_rate_limit(client, world):
    body = {**FORM, "message": "hello", "idempotency_key": "retry-key-0001"}
    assert client.post("/enquiries", json=body).status_code == 201
    codes = [client.post("/enquiries", json=body).status_code for _ in range(15)]
    assert set(codes) == {200}


def test_wholesale_enquiry_with_quantities(client, world):
    a = admin_product(client, world, publish=True)
    b = admin_product(client, world, publish=True, name="Emerald Kanjivaram", price="31000.00", compare_at_price=None)
    body = {
        **FORM, "phone": "+91 98480 00000", "enquiry_type": "wholesale", "business_name": "Rao Silks",
        "items": [{"product_id": a["id"], "quantity": 25}, {"product_id": b["id"], "quantity": 40}],
    }
    r = client.post("/enquiries", json=body)
    assert r.status_code == 201, r.text
    lead = client.get("/admin/enquiries?enquiry_type=wholesale", headers=ADMIN).json()["items"][0]
    assert lead["business_name"] == "Rao Silks"
    assert sorted(i["quantity"] for i in lead["items"]) == [25, 40]

    wa = client.post("/enquiries", json={**body, "channel": "whatsapp"}).json()["whatsapp_url"]
    assert "wholesale quotation" in unquote(wa) and "× 25" in unquote(wa)


def test_wholesale_requires_items_and_form_contact(client, world):
    p = admin_product(client, world, publish=True)
    item = [{"product_id": p["id"], "quantity": 20}]
    # The WhatsApp chat carries the customer's number, so no form contact is needed there.
    assert client.post("/enquiries", json={"enquiry_type": "wholesale", "channel": "whatsapp", "items": item}).status_code == 201
    assert client.post("/enquiries", json={"enquiry_type": "wholesale", "items": item}).status_code == 422
    assert client.post("/enquiries", json={**FORM, "enquiry_type": "wholesale", "message": "prices?"}).status_code == 422


def test_retail_quantity_limit_and_duplicate_lines(client, world):
    p = admin_product(client, world, publish=True)
    r = client.post("/enquiries", json={**FORM, "items": [{"product_id": p["id"], "quantity": 11}]})
    assert r.status_code == 422
    r = client.post("/enquiries", json={**FORM, "items": [{"product_id": p["id"]}, {"product_id": p["id"]}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "duplicate_item"


def test_quote_workflow(client, world):
    p = admin_product(client, world, publish=True)
    client.post("/enquiries", json={**FORM, "enquiry_type": "wholesale", "items": [{"product_id": p["id"], "quantity": 30}]})
    lead = client.get("/admin/enquiries", headers=ADMIN).json()["items"][0]
    url = f"/admin/enquiries/{lead['id']}"

    r = client.patch(url, headers=ADMIN, json={"status": "quoted"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "quote_required"
    past = (date.today() - timedelta(days=1)).isoformat()
    assert client.patch(url, headers=ADMIN, json={"quote_valid_until": past}).status_code == 422

    valid = (date.today() + timedelta(days=14)).isoformat()
    r = client.patch(url, headers=ADMIN, json={"status": "quoted", "quoted_amount": "612000.00", "quote_valid_until": valid})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "quoted" and r.json()["quoted_amount"] == "612000.00"
    assert client.patch(url, headers=ADMIN, json={"status": "converted"}).json()["status"] == "converted"


def test_admin_search_and_staff_only(client, world):
    p = admin_product(client, world, publish=True)
    ref = client.post("/enquiries", json={**FORM, "items": [{"product_id": p["id"]}]}).json()["reference"]
    assert client.get(f"/admin/enquiries?q={ref}", headers=ADMIN).json()["total"] == 1
    assert client.get("/admin/enquiries?q=nobody-matches", headers=ADMIN).json()["total"] == 0
    assert client.get("/admin/enquiries", headers=WORKER).status_code == 403
    assert client.get("/admin/enquiries").status_code == 401
