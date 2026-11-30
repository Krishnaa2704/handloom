from tests.conftest import ADMIN, ADMIN2, WORKER, WORKER2, auth, image_bytes, product_payload


def worker_draft(client, world, headers=WORKER, **kw):
    r = client.post("/worker/submissions", json=product_payload(world, **kw), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, url, headers, name="saree.jpg", data=None, ctype="image/jpeg"):
    return client.post(url, headers=headers, files=[("files", (name, data or image_bytes(), ctype))])


def test_worker_cannot_submit_incomplete(client, world):
    p = worker_draft(client, world)
    r = client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "incomplete"
    assert any(d["field"] == "images" for d in r.json()["error"]["details"])


def test_full_review_and_publish_flow(client, world):
    p = worker_draft(client, world)
    assert p["allowed_actions"] == ["submit", "comment"]
    up = upload(client, f"/worker/submissions/{p['id']}/images", WORKER)
    assert up.status_code == 201
    assert up.json()["images"][0]["status"] == "pending"

    r = client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    assert r.status_code == 200 and r.json()["status"] == "submitted"
    # Locked for the worker while under review.
    assert client.put(f"/worker/submissions/{p['id']}", json=product_payload(world), headers=WORKER).status_code == 403

    queue = client.get("/admin/products?status=awaiting_review", headers=ADMIN).json()
    assert [i["id"] for i in queue["items"]] == [p["id"]]

    assert client.post(f"/admin/products/{p['id']}/start_review", headers=ADMIN).json()["status"] == "under_review"
    # Not publishable before approval.
    assert client.post(f"/admin/products/{p['id']}/publish", headers=ADMIN).status_code == 409
    r = client.post(f"/admin/products/{p['id']}/approve", headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert r.json()["images"][0]["status"] == "approved"

    assert client.get(f"/products/{p['slug']}").status_code == 404  # approved is not public yet
    assert client.post(f"/admin/products/{p['id']}/publish", headers=ADMIN).json()["status"] == "published"
    pub = client.get(f"/products/{p['slug']}")
    assert pub.status_code == 200 and len(pub.json()["images"]) == 1
    assert client.get("/products").json()["total"] == 1

    assert client.post(f"/admin/products/{p['id']}/unpublish", headers=ADMIN).json()["status"] == "approved"
    gone = client.get(f"/products/{p['slug']}")  # was public once: 410, with no product data
    assert gone.status_code == 410 and p["name"] not in gone.text

    history = client.get(f"/admin/products/{p['id']}", headers=ADMIN).json()["reviews"]
    assert [h["action"] for h in history][:4] == ["unpublished", "published", "approved", "review_started"]
    logs = client.get(f"/admin/audit-logs?entity_type=product&entity_id={p['id']}", headers=ADMIN).json()
    assert {"product.approve", "product.publish", "product.submit"} <= {a["action"] for a in logs["items"]}


def test_worker_cannot_publish_or_approve(client, world):
    p = worker_draft(client, world)
    upload(client, f"/worker/submissions/{p['id']}/images", WORKER)
    client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    for action in ("publish", "approve"):
        assert client.post(f"/worker/submissions/{p['id']}/{action}", headers=WORKER).status_code == 422
        assert client.post(f"/admin/products/{p['id']}/{action}", headers=WORKER).status_code == 403


def test_no_self_approval_for_dual_role_user(client, world):
    both = auth("both+mfa")
    p = worker_draft(client, world, headers=both)
    upload(client, f"/worker/submissions/{p['id']}/images", both)
    client.post(f"/worker/submissions/{p['id']}/submit", headers=both)
    r = client.post(f"/admin/products/{p['id']}/approve", headers=both)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "self_approval"
    assert client.post(f"/admin/products/{p['id']}/approve", headers=ADMIN2).status_code == 200


def test_reject_requires_reason_and_worker_sees_it(client, world):
    p = worker_draft(client, world)
    upload(client, f"/worker/submissions/{p['id']}/images", WORKER)
    client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    r = client.post(f"/admin/products/{p['id']}/reject", headers=ADMIN, json={"comment": "  "})
    assert r.status_code == 422 and r.json()["error"]["code"] == "reason_required"
    client.post(f"/admin/products/{p['id']}/reject", headers=ADMIN, json={"comment": "Printed, not handloom"})
    mine = client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()
    assert mine["status"] == "rejected"
    assert mine["rejection_reason"] == "Printed, not handloom"
    assert mine["allowed_actions"] == ["reopen", "comment"]
    assert client.post(f"/worker/submissions/{p['id']}/reopen", headers=WORKER).json()["status"] == "draft"


def test_request_changes_then_resubmit(client, world):
    p = worker_draft(client, world)
    upload(client, f"/worker/submissions/{p['id']}/images", WORKER)
    client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    assert client.post(f"/admin/products/{p['id']}/request_changes", headers=ADMIN).status_code == 422
    client.post(f"/admin/products/{p['id']}/request_changes", headers=ADMIN, json={"comment": "Add pallu photo"})
    r = client.put(f"/worker/submissions/{p['id']}", json=product_payload(world, name="Updated name"), headers=WORKER)
    assert r.status_code == 200 and r.json()["status"] == "changes_requested"
    client.post(f"/worker/submissions/{p['id']}/comment", headers=WORKER, json={"comment": "Done, added it"})
    r = client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    assert r.json()["status"] == "submitted"
    comments = [x["comment"] for x in r.json()["reviews"] if x["comment"]]
    assert "Add pallu photo" in comments and "Done, added it" in comments


def test_workers_only_see_their_own_submissions(client, world):
    p = worker_draft(client, world)
    assert client.get(f"/worker/submissions/{p['id']}", headers=WORKER2).status_code == 404
    assert client.put(f"/worker/submissions/{p['id']}", json=product_payload(world), headers=WORKER2).status_code == 404
    assert upload(client, f"/worker/submissions/{p['id']}/images", WORKER2).status_code == 404
    assert client.get("/worker/submissions", headers=WORKER2).json()["total"] == 0


def test_worker_cannot_set_admin_only_fields(client, world):
    p = worker_draft(client, world, is_featured=True, handloom_verified=True, artisan_info="Weaver family")
    assert p["is_featured"] is False
    assert p["handloom_verified"] is False
    assert p["artisan_info"] is None


def test_assist_flags_issues_without_saving(client, world):
    p = worker_draft(client, world, price="900.00", compare_at_price=None,
                     description="Pure handloom silk from the best weavers, very beautiful and rich looking.")
    r = client.get(f"/worker/submissions/{p['id']}/assist", headers=WORKER)
    assert r.status_code == 200
    body = r.json()
    messages = " ".join(i["message"] for i in body["issues"])
    assert "unusually low" in messages
    assert "handloom or certification claims" in messages
    assert body["ready_to_submit"] is False  # no photos yet
    assert "Rani Pink" in body["suggestions"]["short_description"]
    again = client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()
    assert again["short_description"] is None
