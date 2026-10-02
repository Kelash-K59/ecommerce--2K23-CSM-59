"""Model, validation and business-rule tests (CAT01-CAT05)."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.database import engine

A = "/api/v1/admin"


def pg_code(excinfo) -> str:
    return excinfo.value.orig.pgcode


@pytest.fixture()
def api(client, admin):
    class Api:
        def post(self, url, body):
            return client.post(A + url, json=body, headers=admin)

        def patch(self, url, body):
            return client.patch(A + url, json=body, headers=admin)

        def get(self, url):
            return client.get(A + url, headers=admin)

        def delete(self, url):
            return client.delete(A + url, headers=admin)

    return Api()


def make_category(api, slug="clothing", parent_id=None):
    r = api.post("/categories", {"name": slug, "slug": slug, "parent_id": parent_id})
    assert r.status_code == 201, r.text
    return r.json()


def make_product(api, category_id, slug="tee"):
    r = api.post("/products", {"name": "Tee", "slug": slug, "category_id": category_id})
    assert r.status_code == 201, r.text
    return r.json()


def sku_body(**over):
    body = {"sku_code": "TEE-BLK-M", "price_minor": 150000, "stock_quantity": 5, "options": {"color": "Black", "size": "M"}}
    body.update(over)
    return {k: v for k, v in body.items() if v is not None}


# ---------------------------------------------------------------- categories (CAT01)
class TestCategories:
    def test_create_nest_and_list_as_tree(self, api):
        parent = make_category(api, "clothing")
        make_category(api, "t-shirts", parent["id"])
        r = api.get("/categories")
        assert r.status_code == 200
        assert r.json()["data"][0]["children"][0]["slug"] == "t-shirts"

    def test_duplicate_slug_is_409(self, api):
        make_category(api, "clothing")
        r = api.post("/categories", {"name": "Other", "slug": "clothing"})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "DUPLICATE"

    def test_invalid_slug_and_missing_name_are_422(self, api):
        r = api.post("/categories", {"slug": "Bad Slug"})
        assert r.status_code == 422
        assert len(r.json()["error"]["details"]) >= 2

    def test_category_cannot_be_its_own_parent(self, api):
        a = make_category(api, "a")
        r = api.patch(f"/categories/{a['id']}", {"parent_id": a["id"]})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "CATEGORY_CYCLE"

    def test_cycle_through_descendants_is_rejected(self, api):
        a = make_category(api, "a")
        b = make_category(api, "b", a["id"])
        c = make_category(api, "c", b["id"])
        r = api.patch(f"/categories/{a['id']}", {"parent_id": c["id"]})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "CATEGORY_CYCLE"

    def test_database_trigger_blocks_cycles_when_api_is_bypassed(self, api):
        a = make_category(api, "a")
        b = make_category(api, "b", a["id"])
        with pytest.raises(DBAPIError) as exc, engine.begin() as conn:
            conn.execute(text("UPDATE categories SET parent_id = :b WHERE id = :a"), {"a": a["id"], "b": b["id"]})
        assert pg_code(exc) == "CT001"

    def test_deactivating_parent_deactivates_subtree(self, api):
        a = make_category(api, "a")
        b = make_category(api, "b", a["id"])
        assert api.patch(f"/categories/{a['id']}", {"is_active": False}).status_code == 200
        tree = api.get("/categories").json()["data"]
        assert tree[0]["is_active"] is False
        assert tree[0]["children"][0]["is_active"] is False
        r = api.patch(f"/categories/{b['id']}", {"is_active": True})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "PARENT_INACTIVE"

    def test_cannot_delete_category_with_products(self, api):
        c = make_category(api)
        make_product(api, c["id"])
        assert api.delete(f"/categories/{c['id']}").status_code == 409


# ---------------------------------------------------------------- products (CAT02)
class TestProducts:
    def test_create_returns_draft_product(self, api):
        p = make_product(api, make_category(api)["id"])
        assert p["status"] == "draft"
        assert p["variants"] == []

    def test_required_fields(self, api):
        assert api.post("/products", {}).status_code == 422

    def test_status_cannot_be_set_on_create(self, api):
        c = make_category(api)
        r = api.post("/products", {"name": "x", "slug": "x", "category_id": c["id"], "status": "active"})
        assert r.status_code == 422

    def test_unknown_category_is_422(self, api):
        r = api.post("/products", {"name": "x", "slug": "x", "category_id": 999})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "INVALID_REFERENCE"

    def test_duplicate_slug_is_409(self, api):
        c = make_category(api)
        make_product(api, c["id"], "tee")
        r = api.post("/products", {"name": "Other", "slug": "tee", "category_id": c["id"]})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "DUPLICATE"

    def test_draft_without_sku_ok_but_cannot_be_activated_without_sku(self, api):
        p = make_product(api, make_category(api)["id"])
        r = api.patch(f"/products/{p['id']}", {"status": "active"})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "PRODUCT_NOT_SELLABLE"
        api.post(f"/products/{p['id']}/skus", sku_body())
        ok = api.patch(f"/products/{p['id']}", {"status": "active", "name": "Tee v2"})
        assert ok.status_code == 200
        assert ok.json()["status"] == "active"
        assert ok.json()["name"] == "Tee v2"

    def test_unknown_id_is_404_and_bad_id_is_422(self, api):
        assert api.patch("/products/999", {"name": "x"}).status_code == 404
        assert api.patch("/products/abc", {"name": "x"}).status_code == 422


# ------------------------------------------------ variants and SKUs (CAT03/04/05)
class TestSkus:
    @pytest.fixture()
    def product(self, api):
        return make_product(api, make_category(api)["id"])

    def test_create_sku_with_variant_and_nested_view(self, api, product):
        r = api.post(f"/products/{product['id']}/skus", sku_body())
        assert r.status_code == 201
        assert r.json()["sku_code"] == "TEE-BLK-M"
        assert r.json()["price_minor"] == 150000
        view = api.get(f"/products/{product['id']}").json()
        assert view["variants"][0]["option_values"] == {"color": "Black", "size": "M"}
        assert view["variants"][0]["skus"][0]["stock_quantity"] == 5

    def test_product_without_options_gets_default_variant(self, api, product):
        assert api.post(f"/products/{product['id']}/skus", sku_body(options=None)).status_code == 201
        assert api.get(f"/products/{product['id']}").json()["variants"][0]["option_values"] == {}

    def test_required_fields(self, api, product):
        assert api.post(f"/products/{product['id']}/skus", {}).status_code == 422

    def test_duplicate_sku_code_case_insensitive_is_409(self, api, product):
        url = f"/products/{product['id']}/skus"
        api.post(url, sku_body())
        r = api.post(url, sku_body(sku_code="tee-blk-m", options={"color": "Black", "size": "L"}))
        assert r.status_code == 409
        assert r.json()["error"]["details"][0]["field"] == "sku_code"

    def test_duplicate_sku_code_blocked_by_database(self, api, product):
        url = f"/products/{product['id']}/skus"
        api.post(url, sku_body(sku_code="X1"))
        api.post(url, sku_body(sku_code="X2", options={"color": "Red", "size": "S"}))
        with pytest.raises(DBAPIError) as exc, engine.begin() as conn:
            conn.execute(text("UPDATE skus SET sku_code = 'X1'"))
        assert pg_code(exc) == "23505"

    @pytest.mark.parametrize("field,value", [("price_minor", -1), ("price_minor", 19.99), ("stock_quantity", -3)])
    def test_bad_price_or_stock_is_422(self, api, product, field, value):
        r = api.post(f"/products/{product['id']}/skus", sku_body(**{field: value}))
        assert r.status_code == 422

    def test_negative_stock_blocked_in_api_update_and_in_database(self, api, product):
        sku = api.post(f"/products/{product['id']}/skus", sku_body()).json()
        assert api.patch(f"/skus/{sku['id']}", {"stock_quantity": -1}).status_code == 422
        with pytest.raises(DBAPIError) as exc, engine.begin() as conn:
            conn.execute(text("UPDATE skus SET stock_quantity = -1 WHERE id = :i"), {"i": sku["id"]})
        assert pg_code(exc) == "23514"

    def test_update_price_and_stock_two_skus_may_share_price(self, api, product):
        url = f"/products/{product['id']}/skus"
        a = api.post(url, sku_body()).json()
        b = api.post(url, sku_body(sku_code="TEE-BLK-L", options={"color": "Black", "size": "L"})).json()
        assert a["price_minor"] == b["price_minor"]
        r = api.patch(f"/skus/{a['id']}", {"price_minor": 160000, "stock_quantity": 0})
        assert r.status_code == 200
        assert r.json()["price_minor"] == 160000
        assert r.json()["stock_quantity"] == 0
        assert r.json()["is_active"] is True

    def test_inconsistent_option_names_are_rejected(self, api, product):
        url = f"/products/{product['id']}/skus"
        api.post(url, sku_body())
        r = api.post(url, sku_body(sku_code="TEE-RED", options={"colour": "Red"}))
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "INVALID_COMBINATION"

    def test_missing_combination_is_not_stored_as_fake_sku(self, api, product):
        url = f"/products/{product['id']}/skus"
        api.post(url, sku_body())
        api.post(url, sku_body(sku_code="TEE-WHT-L", options={"color": "White", "size": "L"}))
        with engine.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM variants WHERE product_id = :p"), {"p": product["id"]}).scalar()
        assert n == 2  # Black/L and White/M were never created

    def test_variant_from_other_product_is_rejected(self, api, product):
        other = make_product(api, product["category_id"], "other")
        sku = api.post(f"/products/{other['id']}/skus", sku_body(sku_code="OTHER-1")).json()
        r = api.post(
            f"/products/{product['id']}/skus",
            {"sku_code": "NEW-1", "price_minor": 1, "stock_quantity": 1, "variant_id": sku["variant_id"]},
        )
        assert r.status_code == 422

    def test_last_active_sku_of_active_product_cannot_be_removed(self, api, product):
        sku = api.post(f"/products/{product['id']}/skus", sku_body()).json()
        api.patch(f"/products/{product['id']}", {"status": "active"})
        assert api.patch(f"/skus/{sku['id']}", {"is_active": False}).status_code == 422
        assert api.delete(f"/skus/{sku['id']}").status_code == 422

    def test_deleting_product_removes_variants_and_skus(self, api, product):
        api.post(f"/products/{product['id']}/skus", sku_body())
        assert api.delete(f"/products/{product['id']}").status_code == 204
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM skus")).scalar() == 0
