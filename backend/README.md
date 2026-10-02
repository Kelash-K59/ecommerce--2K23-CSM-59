# Backend (FastAPI + PostgreSQL) - Sprint 2 setup

Catalog data foundation: categories, products, variants, SKUs, with an authenticated admin API.
Design decisions, ERD and route documentation: [`../docs/SPRINT_2.md`](../docs/SPRINT_2.md).

## Local setup

Requirements: Python 3.10+, PostgreSQL 14+.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # then edit the values (never commit .env)

createdb ecommerce && createdb ecommerce_test    # or create both in pgAdmin
alembic upgrade head                 # run migrations
python -m app.seed                   # demo categories/products/SKUs + admin user
uvicorn app.main:app --reload        # http://localhost:8000  (interactive docs: /docs)
```

## Tests

```bash
pytest -v
```

Tests run against `TEST_DATABASE_URL` (its tables are truncated before every test). Migrations are applied automatically.

## Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy URL of the app database |
| `TEST_DATABASE_URL` | Separate database used only by `pytest` |
| `JWT_SECRET` | Secret used to sign admin tokens (set a long random value) |
| `JWT_EXPIRE_MINUTES` | Token lifetime in minutes (default 120) |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | Demo administrator created by `python -m app.seed` |

## Authentication

`POST /api/v1/auth/login` with `{"email","password"}` returns a token. Send `Authorization: Bearer <token>` to every `/api/v1/admin/*` route.

## Structure

```
backend/
  alembic.ini
  alembic/            migrations (versions/0001_catalog_foundation.py)
  app/
    main.py           FastAPI app + routers
    config.py, database.py, models.py, schemas.py
    security.py, deps.py     JWT + admin-only dependency
    errors.py         consistent error responses
    seed.py           python -m app.seed
    routers/          auth, categories, products, skus
  tests/              pytest: authorization + catalog rules
  requirements.txt
```
