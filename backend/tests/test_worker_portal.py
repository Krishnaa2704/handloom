"""Worker portal: idempotent uploads and draft creation, optimistic concurrency,
"start from my last saree", status tabs with reviewer feedback, and permissions."""
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.database import engine
from tests.conftest import ADMIN, BACKEND, WORKER, WORKER2, image_bytes, product_payload


def draft(client, world, headers=WORKER, **kw):
    r = client.post("/worker/submissions", json=product_payload(world, **kw), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def put_one(client, pid, key=None, data=None, headers=WORKER, name="saree.jpg"):
    h = dict(headers)
    if key:
        h["Idempotency-Key"] = key
    return client.post(f"/worker/submissions/{pid}/images/upload", headers=h,
                       files={"file": (name, data or image_bytes(), "image/jpeg")})


# ---------------- idempotent uploads ----------------
def test_upload_retry_with_same_key_returns_same_image(client, world):
    p = draft(client, world)
    data = image_bytes()
    first = put_one(client, p["id"], "photo-key-0001", data)
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "pending" and first.json()["upload_key"] == "photo-key-0001"
    again = put_one(client, p["id"], "photo-key-0001", data)
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    imgs = client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()["images"]
    assert len(imgs) == 1


def test_different_key_creates_new_image(client, world):
    p = draft(client, world)
    a = put_one(client, p["id"], "photo-key-aaaa", image_bytes(color=(10, 20, 30)))
    b = put_one(client, p["id"], "photo-key-bbbb", image_bytes(color=(200, 20, 30)))
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] != b.json()["id"]
    assert len(client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()["images"]) == 2


def test_same_photo_new_key_is_duplicate_and_reused_key_with_other_photo_conflicts(client, world):
    p = draft(client, world)
    data = image_bytes()
    assert put_one(client, p["id"], "photo-key-1111", data).status_code == 201
    dup = put_one(client, p["id"], "photo-key-2222", data)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_image"
    other = put_one(client, p["id"], "photo-key-1111", image_bytes(color=(1, 2, 3)))
    assert other.status_code == 409 and other.json()["error"]["code"] == "upload_key_reused"


def test_upload_replay_still_works_after_submit_but_new_uploads_are_locked(client, world):
    p = draft(client, world)
    data = image_bytes()
    first = put_one(client, p["id"], "photo-key-3333", data).json()
    assert client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER).status_code == 200
    replay = put_one(client, p["id"], "photo-key-3333", data)
    assert replay.status_code == 200 and replay.json()["id"] == first["id"]
    assert put_one(client, p["id"], "photo-key-4444", image_bytes(color=(9, 9, 9))).status_code == 403


def test_upload_key_validation_and_other_workers_blocked(client, world):
    p = draft(client, world)
    assert put_one(client, p["id"], "bad key!").status_code == 422
    assert put_one(client, p["id"], "photo-key-5555", headers=WORKER2).status_code == 404
    # Without a key it still works (not idempotent).
    assert put_one(client, p["id"]).status_code == 201


def test_invalid_upload_is_rejected_and_not_stored(client, world):
    p = draft(client, world)
    r = put_one(client, p["id"], "photo-key-6666", data=b"not an image")
    assert r.status_code == 422
    assert client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()["images"] == []


# ---------------- idempotent draft creation ----------------
def test_create_with_same_key_returns_same_draft(client, world):
    h = {**WORKER, "Idempotency-Key": "create-key-0001"}
    a = client.post("/worker/submissions", json=product_payload(world), headers=h)
    b = client.post("/worker/submissions", json=product_payload(world), headers=h)
    assert a.status_code == 201 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    assert client.get("/worker/submissions", headers=WORKER).json()["total"] == 1
    # Another worker can never get the draft through the key.
    other = client.post("/worker/submissions", json=product_payload(world), headers={**WORKER2, "Idempotency-Key": "create-key-0001"})
    assert other.status_code == 409 and other.json()["error"]["code"] == "idempotency_key_reused"


# ---------------- optimistic concurrency ----------------
def test_stale_save_gets_409_and_fresh_save_passes(client, world):
    p = draft(client, world)
    base = p["updated_at"]
    first = client.put(f"/worker/submissions/{p['id']}", headers=WORKER,
                       json=product_payload(world, name="Tab one name", expected_updated_at=base))
    assert first.status_code == 200, first.text
    assert first.json()["updated_at"] != base
    stale = client.put(f"/worker/submissions/{p['id']}", headers=WORKER,
                       json=product_payload(world, name="Tab two name", expected_updated_at=base))
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "edit_conflict"
    assert client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()["name"] == "Tab one name"
    fresh = client.put(f"/worker/submissions/{p['id']}", headers=WORKER,
                       json=product_payload(world, name="Tab two name", expected_updated_at=first.json()["updated_at"]))
    assert fresh.status_code == 200 and fresh.json()["name"] == "Tab two name"


def test_tag_only_change_moves_version(client, world):
    p = draft(client, world)
    r = client.put(f"/worker/submissions/{p['id']}", headers=WORKER,
                   json=product_payload(world, tags=["Festive"], expected_updated_at=p["updated_at"]))
    assert r.status_code == 200 and r.json()["updated_at"] != p["updated_at"]


def test_status_change_elsewhere_conflicts(client, world):
    p = draft(client, world)
    put_one(client, p["id"], "photo-key-7777")
    loaded = client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()
    client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    r = client.put(f"/worker/submissions/{p['id']}", headers=WORKER,
                   json=product_payload(world, expected_updated_at=loaded["updated_at"]))
    assert r.status_code in (403, 409)  # locked for review; never silently saved


def test_save_without_version_is_still_accepted(client, world):
    p = draft(client, world)
    assert client.put(f"/worker/submissions/{p['id']}", headers=WORKER, json=product_payload(world, name="No version")).status_code == 200


def test_completeness_is_reported(client, world):
    p = draft(client, world)
    assert [i["field"] for i in p["completeness"]] == ["images"]
    put_one(client, p["id"], "photo-key-8888")
    assert client.get(f"/worker/submissions/{p['id']}", headers=WORKER).json()["completeness"] == []


# ---------------- start from my last saree ----------------
def test_last_saree_copies_details_only_from_own_saree(client, world):
    assert client.get("/worker/last-saree", headers=WORKER).json() is None
    mine = draft(client, world, sku="MY-SKU-1", care_instructions="Dry clean only", occasion="Wedding")
    put_one(client, mine["id"], "photo-key-9999")
    draft(client, world, headers=WORKER2, name="Other worker saree", price="999.00", compare_at_price=None)
    r = client.get("/worker/last-saree", headers=WORKER).json()
    assert r["source"]["id"] == mine["id"]
    f = r["fields"]
    assert f["category_id"] == world["category_id"] and f["material_id"] == world["material_id"]
    assert f["weave_type"] == "Korvai" and f["border_type"] == "Temple border"
    assert f["care_instructions"] == "Dry clean only" and f["occasion"] == "Wedding"
    assert f["price"] == "24500.00"
    for banned in ("sku", "slug", "name", "images", "description", "primary_color_id", "secondary_color_ids", "variants"):
        assert banned not in f
    # Worker 2 only ever sees their own.
    assert client.get("/worker/last-saree", headers=WORKER2).json()["fields"]["price"] == "999.00"
    # Excluding the current draft.
    assert client.get(f"/worker/last-saree?exclude_id={mine['id']}", headers=WORKER).json() is None


def test_recent_choices_are_own_only(client, world):
    draft(client, world, headers=WORKER2, primary_color_id=world["color2_id"], weave_type="Jamdani")
    draft(client, world, weave_type="Korvai")
    recent = client.get("/worker/options", headers=WORKER).json()["recent"]
    assert recent["color_ids"] == [world["color_id"]]
    assert recent["weave_types"] == ["Korvai"]


# ---------------- list, tabs and feedback ----------------
def test_tabs_counts_and_feedback(client, world):
    a = draft(client, world, name="Needs changes saree")
    put_one(client, a["id"], "photo-key-a001")
    client.post(f"/worker/submissions/{a['id']}/submit", headers=WORKER)
    client.post(f"/admin/products/{a['id']}/request_changes", headers=ADMIN, json={"comment": "Retake the pallu photo"})
    b = draft(client, world, name="Plain draft saree", price="12000.00", compare_at_price=None)
    draft(client, world, headers=WORKER2, name="Someone else's saree")

    counts = client.get("/worker/summary", headers=WORKER).json()["counts"]
    assert counts["changes"] == 1 and counts["drafts"] == 1 and counts["all"] == 2 and counts["approved"] == 0

    changes = client.get("/worker/submissions?tab=changes", headers=WORKER).json()
    assert [i["id"] for i in changes["items"]] == [a["id"]]
    item = changes["items"][0]
    assert item["feedback"] == "Retake the pallu photo" and item["feedback_action"] == "changes_requested"
    assert item["missing"] == []

    drafts = client.get("/worker/submissions?tab=drafts", headers=WORKER).json()["items"]
    assert [i["id"] for i in drafts] == [b["id"]]
    assert drafts[0]["missing"] == ["Upload at least one original photo"] and drafts[0]["feedback"] is None

    # Newest activity first: the reviewer's request is the latest event on item a.
    allitems = client.get("/worker/submissions?tab=all", headers=WORKER).json()["items"]
    assert {i["id"] for i in allitems} == {a["id"], b["id"]}

    # Correct and resubmit.
    r = client.put(f"/worker/submissions/{a['id']}", headers=WORKER, json=product_payload(world, name="Needs changes saree"))
    assert r.status_code == 200
    assert client.post(f"/worker/submissions/{a['id']}/submit", headers=WORKER).json()["status"] == "submitted"
    assert client.get("/worker/summary", headers=WORKER).json()["counts"]["in_review"] == 1


def test_workers_still_cannot_approve_publish_or_feature(client, world):
    p = draft(client, world, is_featured=True)
    assert p["is_featured"] is False
    put_one(client, p["id"], "photo-key-b001")
    client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    for action in ("approve", "publish"):
        assert client.post(f"/worker/submissions/{p['id']}/{action}", headers=WORKER).status_code == 422
        assert client.post(f"/admin/products/{p['id']}/{action}", headers=WORKER).status_code == 403
    assert client.get(f"/worker/submissions/{p['id']}", headers=WORKER2).status_code == 404
    assert client.get("/worker/submissions?tab=all", headers=WORKER2).json()["total"] == 0


# ---------------- migration round trip ----------------
def test_migration_0007_round_trip_keeps_rows(client, world):
    p = draft(client, world)
    put_one(client, p["id"], "photo-key-c001")
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    try:
        command.downgrade(cfg, "0003")
        with engine.connect() as conn:
            cols = conn.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_name='product_images'"
            )).scalars().all()
            assert "upload_key" not in cols
            assert conn.execute(text("SELECT count(*) FROM product_images")).scalar() == 1
    finally:
        command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM product_images WHERE upload_key IS NULL")).scalar() == 1
