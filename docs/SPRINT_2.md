# Sprint 2: Catalog Data Foundation

**Course:** E-Commerce | **Student:** Kelash | **Roll No:** 2K23-CSM-59 | 
**Stack (from Sprint 1):** React + FastAPI + PostgreSQL. Backend: SQLAlchemy 2, Alembic migrations, JWT auth, pytest.

---

## 1. Sprint goal and scope boundary

**Goal:** Given a product catalog administrator, the system persists categories, products, variants and SKUs without losing identity, relationship, price or inventory meaning.

| In scope (implemented) | Out of scope (Sprint 3 or later) |
|---|---|
| Category tree (slug, parent, deactivate) | Dynamic specifications (column + CHECK only; no API) |
| Product create/edit, status, category | Asset upload (table only; no API) |
| Variants and SKUs: unique code, price, stock, active | Public catalog search and reads |
| Authenticated admin API (JWT, admin role) | Publication workflows |
| Constraints, migrations, seed, tests | Cart, checkout, payments, shipping, orders |

## 2. Sprint 1 decisions reused or changed

Link: [`docs/SPRINT_1.md`](SPRINT_1.md)

| Sprint 1 decision | Sprint 2 treatment |
|---|---|
| MVP scope and target audience | Reused unchanged; only the admin catalog slice is built |
| Technology stack (React, FastAPI, PostgreSQL) | Reused; this sprint adds SQLAlchemy, Alembic, PyJWT and pytest on the backend |
| Initial ERD (Users, Carts, Cart_Items, Orders, Order_Items) | **Extended**, not replaced. Users is implemented (needed for admin auth); Carts/Orders stay planned |
| Product specifications approach | **JSONB on Product** chosen (see rule in 3.3) |
| Cart_Items → Products (manual's sample diagram) | **Changed** to Cart_Items → **SKUs**, because price and stock live on the SKU and Sprint 3 must consume SKU identities |

## 3. Updated ERD and data dictionary

### 3.1 ERD

```mermaid
erDiagram
    USERS {
        bigint id PK
        varchar email UK
        varchar password_hash
        varchar role "admin or customer"
        timestamptz created_at
    }
    CATEGORIES {
        bigint id PK
        bigint parent_id FK "nullable, self reference"
        varchar name
        varchar slug UK
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    PRODUCTS {
        bigint id PK
        bigint category_id FK "NOT NULL, canonical category"
        varchar name
        varchar slug UK
        text description
        varchar status "draft, active, archived"
        jsonb specifications "object only"
        timestamptz created_at
        timestamptz updated_at
    }
    VARIANTS {
        bigint id PK
        bigint product_id FK
        jsonb option_values "UK with product_id"
        timestamptz created_at
        timestamptz updated_at
    }
    SKUS {
        bigint id PK
        bigint variant_id FK
        varchar sku_code UK "uppercase"
        bigint price_minor "CHECK >= 0"
        char currency "default PKR"
        int stock_quantity "CHECK >= 0"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    ASSETS {
        bigint id PK
        bigint product_id FK
        bigint variant_id FK "nullable"
        varchar storage_key
        varchar role "primary, gallery, thumbnail"
        varchar alt_text
        int sort_order
    }
    CARTS {
        bigint id PK "planned Sprint 3"
        bigint user_id FK
    }
    CART_ITEMS {
        bigint id PK "planned Sprint 3"
        bigint cart_id FK
        bigint sku_id FK
        int quantity
    }
    ORDERS {
        bigint id PK "planned"
        bigint user_id FK
    }
    ORDER_ITEMS {
        bigint id PK "planned"
        bigint order_id FK
        bigint sku_id FK
        varchar sku_code_snapshot
        bigint unit_price_minor_snapshot
        int quantity
    }

    CATEGORIES ||--o{ CATEGORIES : "parent of"
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--o{ VARIANTS : has
    VARIANTS ||--o{ SKUS : materializes
    PRODUCTS ||--o{ ASSETS : displays
    VARIANTS |o--o{ ASSETS : "optionally shown in"
    USERS ||--o{ CARTS : owns
    USERS ||--o{ ORDERS : places
    CARTS ||--o{ CART_ITEMS : holds
    SKUS ||--o{ CART_ITEMS : selected_as
    ORDERS ||--o{ ORDER_ITEMS : contains
    SKUS ||--o{ ORDER_ITEMS : sold_as
```

### 3.2 Relationships, cardinality and delete/update policy

| Relationship | Cardinality | ON DELETE | ON UPDATE | Reason |
|---|---|---|---|---|
| categories.parent_id → categories | 0..1 parent : 0..N children | RESTRICT | CASCADE | Never orphan a subtree silently |
| products.category_id → categories | N products : 1 category | RESTRICT | CASCADE | A category in use cannot be deleted |
| variants.product_id → products | 1 product : 0..N variants | CASCADE | CASCADE | Variants have no meaning without the product |
| skus.variant_id → variants | 1 variant : 0..N SKUs | CASCADE | CASCADE | Same; blocked later by order_items RESTRICT |
| assets.product_id → products | 1 : 0..N | CASCADE | CASCADE | Assets belong to the product |
| assets.variant_id → variants | 0..1 : 0..N | SET NULL | CASCADE | Asset falls back to product level |
| *(planned)* cart_items.sku_id → skus | N : 1 | RESTRICT | CASCADE | A SKU in a cart cannot vanish |
| *(planned)* order_items.sku_id → skus | N : 1 | RESTRICT | CASCADE | Order history must stay intact |

### 3.3 Data dictionary (key rules)

| Table.column | Type | Rule |
|---|---|---|
| categories.slug / products.slug | text | UNIQUE; regex `^[a-z0-9]+(-[a-z0-9]+)*$` |
| categories.parent_id | bigint | Trigger `categories_no_cycle` rejects self/ancestor parents (SQLSTATE CT001) |
| products.status | text | CHECK in (`draft`,`active`,`archived`); default `draft` |
| products.specifications | jsonb | **Validation rule:** `jsonb_typeof(specifications) = 'object'`; per-key schema is added in Sprint 3 |
| variants.option_values | jsonb | Object; UNIQUE (product_id, option_values) so a combination exists once. `{}` = default variant |
| skus.sku_code | text | UNIQUE, stored UPPERCASE (CHECK), 2–64 chars; API upper-cases input so `abc-1` and `ABC-1` collide |
| skus.price_minor | bigint | **Integer minor units** (150000 = PKR 1,500.00); CHECK ≥ 0; no floats |
| skus.stock_quantity | integer | CHECK ≥ 0 (negative stock impossible even via raw SQL) |
| skus.is_active | boolean | Controls sellability |

## 4. Administration routes

Base URL `http://localhost:8000` (interactive OpenAPI docs at `/docs`). All admin routes need `Authorization: Bearer <token>` (admin role). Login: `POST /api/v1/auth/login` `{"email","password"}` → `200 {"token","role"}`.

| Method | Route | Purpose | Success |
|---|---|---|---|
| POST | /api/v1/admin/categories | Create category | 201 |
| GET | /api/v1/admin/categories | Category tree | 200 |
| PATCH | /api/v1/admin/categories/:id | Rename, re-parent, (de)activate | 200 |
| DELETE | /api/v1/admin/categories/:id | Delete unused category | 204 |
| POST | /api/v1/admin/products | Create **draft** product | 201 |
| GET | /api/v1/admin/products | List products with variants and SKUs | 200 |
| GET | /api/v1/admin/products/:id | One product (nested) | 200 |
| PATCH | /api/v1/admin/products/:id | Update content/status/category | 200 |
| DELETE | /api/v1/admin/products/:id | Delete product (cascades variants/SKUs) | 204 |
| POST | /api/v1/admin/products/:id/skus | Add SKU (creates/reuses its variant) | 201 |
| PATCH | /api/v1/admin/skus/:id | Update price, stock, active | 200 |
| DELETE | /api/v1/admin/skus/:id | Delete SKU | 204 |

**Request fields**

| Route | Body fields |
|---|---|
| POST categories | `name` (req), `slug` (req), `parent_id` (opt, nullable) |
| PATCH categories/:id | any of `name`, `slug`, `parent_id`, `is_active` |
| POST products | `name`, `slug`, `category_id` (req); `description` (opt). `status` not accepted (always draft) |
| PATCH products/:id | any of `name`, `slug`, `description`, `status`, `category_id` |
| POST products/:id/skus | `sku_code`, `price_minor` (int ≥ 0), `stock_quantity` (int ≥ 0) (req); `is_active` (default true); **either** `options` (e.g. `{"color":"Black","size":"M"}`; omit for default variant) **or** `variant_id` |
| PATCH skus/:id | any of `price_minor`, `stock_quantity`, `is_active` |

**Status codes:** 200/201/204 success · 401 missing/invalid token · 403 not an admin · 404 not found · 409 duplicate slug/SKU or record still referenced · 422 validation or business-rule failure (including malformed ids and invalid JSON).

**Consistent error shape**

```json
{ "error": { "code": "DUPLICATE", "message": "A SKU with this code already exists",
             "details": [ { "field": "sku_code", "message": "A SKU with this code already exists" } ] } }
```

Error codes: `UNAUTHENTICATED`, `FORBIDDEN`, `INVALID_CREDENTIALS`, `VALIDATION_ERROR`, `DUPLICATE`, `INVALID_REFERENCE`, `IN_USE`, `CATEGORY_CYCLE`, `PARENT_INACTIVE`, `PRODUCT_NOT_SELLABLE`, `INVALID_COMBINATION`, `CONSTRAINT_VIOLATION`, `NOT_FOUND`, `METHOD_NOT_ALLOWED`.

**Example: add a SKU**

```http
POST /api/v1/admin/products/1/skus
Authorization: Bearer <redacted>
{ "sku_code": "TEE-BLK-M", "price_minor": 150000, "stock_quantity": 25,
  "options": { "color": "Black", "size": "M" } }
```
```http
201 Created
{ "id": 1, "variant_id": 1, "sku_code": "TEE-BLK-M", "price_minor": 150000, "currency": "PKR",
  "stock_quantity": 25, "is_active": true, "created_at": "...", "updated_at": "..." }
```

## 5. Data integrity and authorization decisions

* **Defence in depth:** Pydantic validates requests (422); the database independently enforces UNIQUE, FK, CHECK and the cycle trigger. A duplicate that slips past the API is mapped from PostgreSQL error `23505` to a 409, never a stack trace.
* **Authorization:** The `require_admin` FastAPI dependency is attached to every `/api/v1/admin` router: no/invalid token → 401, valid token without `admin` role → 403.
* **Money** is an integer in minor units; **stock** is an integer with `CHECK (>= 0)`.
* **Valid combinations only (CAT04):** a variant row is created *together with* a SKU, never alone, so a missing combination (e.g. White/L) simply does not exist. All variants of one product must use the same option names.

### Business-rule answers (manual section 8)

1. **Draft without SKU? Published without sellable SKU?** A draft may have no SKU. Setting `status: active` returns 422 `PRODUCT_NOT_SELLABLE` unless the product has at least one active SKU, and the last active SKU of an active product cannot be deactivated or deleted. *Example:* seed product "Hardcover Notebook A5" is a SKU-less draft.
2. **One or many categories?** One canonical category (`products.category_id NOT NULL`). It keeps breadcrumbs and URLs unambiguous and avoids duplicate listings. A `product_categories` join table can be added later without changing SKUs.
3. **Parent category deactivated?** Its whole subtree is deactivated in the same transaction. Products are untouched but will be hidden from public reads in Sprint 3. A child cannot be re-activated while its parent is inactive (`PARENT_INACTIVE`). Re-activating a parent does not auto-reactivate children.
4. **Out-of-stock SKU in a public response?** The SKU stays `is_active = true` with `stock_quantity = 0`; Sprint 3 will derive `"available": false, "stock_status": "out_of_stock"`. It is not deleted or hidden. *Example:* seed SKU `TEE-BLK-L`.
5. **Same price? Price override?** Yes, SKUs may share a price (no uniqueness). No override: the SKU is the single source of price; sale/override pricing is future work.
6. **Negative stock and duplicate SKU codes?** `CHECK (stock_quantity >= 0)` plus API validation; `UNIQUE (sku_code)` on an upper-cased code plus API normalisation.
7. **Deactivated product referenced by a cart/order?** Carts/orders will reference **SKU ids** with `ON DELETE RESTRICT`, so referenced SKUs/products cannot be hard-deleted (409). Retire them via `status = archived` / `is_active = false`. Orders will snapshot `sku_code`, name and unit price.

## 6. Seed data and demonstration

```bash
cd backend
alembic upgrade head      # migrations
python -m app.seed        # safe to re-run; resets catalog tables
uvicorn app.main:app --reload
```

Seed creates: categories **Clothing > T-Shirts** and **Home & Kitchen > Mugs** (2 levels); products **Classic Cotton Tee** (3 variants), **Ceramic Mug 350ml** (default variant), **Hardcover Notebook A5** (draft, no SKU); **4 SKUs** (`TEE-BLK-M`, `TEE-BLK-L` out of stock, `TEE-WHT-M`, `MUG-350`); **White/L is the intentionally unavailable combination** (never created).

### Admin demonstration (run, then paste your real output below, redacting tokens)

```bash
BASE=http://localhost:8000
TOKEN=$(curl -s $BASE/api/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"'$ADMIN_EMAIL'","password":"'$ADMIN_PASSWORD'"}' | python -c 'import sys,json;print(json.load(sys.stdin)["token"])')
H=(-H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json')

curl -s "${H[@]}" $BASE/api/v1/admin/categories -d '{"name":"Shoes","slug":"shoes"}'
curl -s "${H[@]}" $BASE/api/v1/admin/products -d '{"name":"Runner","slug":"runner","category_id":5}'
curl -s "${H[@]}" $BASE/api/v1/admin/products/4/skus \
  -d '{"sku_code":"RUN-42","price_minor":450000,"stock_quantity":10,"options":{"size":"42"}}'
curl -s "${H[@]}" $BASE/api/v1/admin/products/4
curl -s "${H[@]}" -X POST $BASE/api/v1/admin/products/4/skus \
  -d '{"sku_code":"run-42","price_minor":450000,"stock_quantity":1,"options":{"size":"43"}}'   # expect 409
```

**Evidence (replace with real output):**

```text
<paste: category 201 response>
<paste: product 201 response>
<paste: SKU 201 response>
<paste: GET product with nested variants/SKUs>
<paste: duplicate SKU 409 response>
```

## 7. Test strategy, command and result

Strategy: pytest and FastAPI's TestClient drive the real app against a dedicated PostgreSQL test database (Alembic migrations run automatically, tables truncated before each test). Every business rule has a success path and at least one rejection path; several rules are also tested by writing raw SQL to prove the database enforces them.

| Area | Covered by tests |
|---|---|
| Product and SKU creation | required fields, defaults, nested response |
| Duplicates | duplicate category/product slug (409), duplicate SKU incl. case difference, DB-level unique |
| Hierarchy | self-parent, A>B>C cycle, DB trigger bypass attempt, subtree deactivation, parent-inactive rule |
| Variants / stock / price | negative or fractional price, negative stock (API and DB), inconsistent options, no fake combinations, foreign variant_id, last-active-SKU rule |
| Authorization | all 7 baseline admin routes: 401 without token, 403 for customer role, garbage token |

Command (from `backend/`): `pytest -v`

**Result (replace with your real output):**

```text
<paste final pytest summary line, e.g. "NN passed in X.XXs">
```

## 8. Known limitations and Sprint 3 backlog

**Limitations:** no refresh tokens or user registration (admin created by seed); products have one category; no pagination/filtering on admin lists; `price_minor` is single-currency (PKR default); assets and specifications exist as schema only; the "last active SKU" rule is checked in the API, not a DB trigger.

**Sprint 3 backlog (builds on SKU ids, does not duplicate pricing):**
1. Dynamic specifications with per-key validation.
2. Asset upload and `assets` API.
3. Public catalog reads (hide inactive categories/products; derive `available`/`stock_status`).
4. Publication rules and workflow.
5. Cart and Cart_Items referencing `skus.id`; stock re-validation at checkout.
6. Add `product_categories` if multi-category is needed.
