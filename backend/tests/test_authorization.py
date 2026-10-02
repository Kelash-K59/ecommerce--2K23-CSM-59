"""CAT06: administrative routes reject unauthenticated and unauthorized requests."""
import pytest

SKU = {"sku_code": "TEE-BLK-M", "price_minor": 1000, "stock_quantity": 1}
ROUTES = [
    ("post", "/api/v1/admin/products", {"name": "x", "slug": "x", "category_id": 1}),
    ("patch", "/api/v1/admin/products/1", {"name": "x"}),
    ("post", "/api/v1/admin/products/1/skus", SKU),
    ("patch", "/api/v1/admin/skus/1", {"stock_quantity": 1}),
    ("get", "/api/v1/admin/products", None),
    ("post", "/api/v1/admin/categories", {"name": "x", "slug": "x"}),
    ("get", "/api/v1/admin/categories", None),
]


def call(client, method, url, body, headers=None):
    return getattr(client, method)(url, headers=headers or {}, **({"json": body} if body is not None else {}))


@pytest.mark.parametrize("method,url,body", ROUTES)
def test_missing_token_is_401(client, method, url, body):
    r = call(client, method, url, body)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("method,url,body", ROUTES)
def test_non_admin_token_is_403(client, customer, method, url, body):
    r = call(client, method, url, body, customer)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


def test_garbage_token_is_401(client):
    r = client.get("/api/v1/admin/categories", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
