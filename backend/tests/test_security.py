from tests.conftest import ADMIN, WORKER, auth


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["database"] == "connected"


def test_no_token_is_unauthorized(client, world):
    r = client.get("/admin/dashboard")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_invalid_token_is_unauthorized(client, world):
    assert client.get("/auth/me", headers=auth("bad")).status_code == 401


def test_unknown_firebase_user_is_not_staff(client, world):
    r = client.get("/auth/me", headers=auth("stranger"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "not_staff"


def test_disabled_user_is_blocked(client, world):
    r = client.get("/worker/submissions", headers=auth("disabled"))
    assert r.json()["error"]["code"] == "account_disabled"


def test_worker_cannot_use_admin_routes(client, world):
    for method, path in [("get", "/admin/dashboard"), ("get", "/admin/users"), ("post", "/admin/products/1/publish"),
                         ("get", "/admin/audit-logs"), ("post", "/admin/ai/generate")]:
        r = getattr(client, method)(path, headers=WORKER)
        assert r.status_code == 403, path


def test_admin_needs_mfa(client, world):
    r = client.get("/admin/dashboard", headers=auth("admin"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "mfa_required"
    me = client.get("/auth/me", headers=auth("admin")).json()
    assert me["mfa_required"] is True and me["mfa_passed"] is False
    assert client.get("/admin/dashboard", headers=ADMIN).status_code == 200


def test_admin_is_not_a_worker(client, world):
    assert client.get("/worker/submissions", headers=ADMIN).status_code == 403


def test_error_shape_for_missing_record(client, world):
    r = client.get("/admin/products/9999", headers=ADMIN)
    assert r.status_code == 404
    body = r.json()["error"]
    assert body["code"] == "not_found" and "message" in body


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
