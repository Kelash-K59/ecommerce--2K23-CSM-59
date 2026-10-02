"""catalog foundation: users, categories, products, variants, skus, assets

Revision ID: 0001
Revises:
Create Date: 2026-10-02
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Money = integer minor units (paisa). Never floating point.
UPGRADE_SQL = r"""
CREATE TABLE users (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email         text        NOT NULL,
  password_hash text        NOT NULL,
  role          text        NOT NULL DEFAULT 'customer' CHECK (role IN ('admin', 'customer')),
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_uq ON users (lower(email));

CREATE TABLE categories (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  parent_id  bigint REFERENCES categories (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  name       text        NOT NULL CHECK (length(btrim(name)) > 0),
  slug       text        NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  is_active  boolean     NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT categories_slug_uq UNIQUE (slug)
);
CREATE INDEX categories_parent_idx ON categories (parent_id);

-- A category can never become its own ancestor (enforced in the database).
CREATE FUNCTION prevent_category_cycle() RETURNS trigger AS $$
BEGIN
  IF NEW.parent_id IS NULL THEN
    RETURN NEW;
  END IF;
  IF NEW.parent_id = NEW.id THEN
    RAISE EXCEPTION 'A category cannot be its own parent' USING ERRCODE = 'CT001';
  END IF;
  IF TG_OP = 'UPDATE' AND EXISTS (
    WITH RECURSIVE ancestors AS (
      SELECT id, parent_id FROM categories WHERE id = NEW.parent_id
      UNION ALL
      SELECT c.id, c.parent_id FROM categories c JOIN ancestors a ON c.id = a.parent_id
    )
    SELECT 1 FROM ancestors WHERE id = NEW.id
  ) THEN
    RAISE EXCEPTION 'Category hierarchy cannot contain a cycle' USING ERRCODE = 'CT001';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER categories_no_cycle
  BEFORE INSERT OR UPDATE OF parent_id ON categories
  FOR EACH ROW EXECUTE FUNCTION prevent_category_cycle();

CREATE TABLE products (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  category_id    bigint      NOT NULL REFERENCES categories (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  name           text        NOT NULL CHECK (length(btrim(name)) > 0),
  slug           text        NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  description    text        NOT NULL DEFAULT '',
  status         text        NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'archived')),
  -- Specification rule: JSONB object only. Per-key validation arrives in Sprint 3.
  specifications jsonb       NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(specifications) = 'object'),
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT products_slug_uq UNIQUE (slug)
);
CREATE INDEX products_category_idx ON products (category_id);

CREATE TABLE variants (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id    bigint      NOT NULL REFERENCES products (id) ON DELETE CASCADE ON UPDATE CASCADE,
  -- e.g. {"color":"Black","size":"M"}; {} = the single default variant
  option_values jsonb       NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(option_values) = 'object'),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT variants_product_options_uq UNIQUE (product_id, option_values)
);

CREATE TABLE skus (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  variant_id     bigint      NOT NULL REFERENCES variants (id) ON DELETE CASCADE ON UPDATE CASCADE,
  sku_code       text        NOT NULL CHECK (sku_code = upper(sku_code) AND length(sku_code) BETWEEN 2 AND 64),
  price_minor    bigint      NOT NULL CHECK (price_minor >= 0),
  currency       char(3)     NOT NULL DEFAULT 'PKR',
  stock_quantity integer     NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
  is_active      boolean     NOT NULL DEFAULT true,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT skus_code_uq UNIQUE (sku_code)
);
CREATE INDEX skus_variant_idx ON skus (variant_id);

-- Table only in Sprint 2 (upload is Sprint 3).
CREATE TABLE assets (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id  bigint      NOT NULL REFERENCES products (id) ON DELETE CASCADE ON UPDATE CASCADE,
  variant_id  bigint      REFERENCES variants (id) ON DELETE SET NULL ON UPDATE CASCADE,
  storage_key text        NOT NULL,
  role        text        NOT NULL DEFAULT 'gallery' CHECK (role IN ('primary', 'gallery', 'thumbnail')),
  alt_text    text        NOT NULL DEFAULT '',
  sort_order  integer     NOT NULL DEFAULT 0,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX assets_product_idx ON assets (product_id, sort_order);
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS assets, skus, variants, products CASCADE;
DROP TABLE IF EXISTS categories CASCADE;
DROP FUNCTION IF EXISTS prevent_category_cycle();
DROP TABLE IF EXISTS users CASCADE;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UPGRADE_SQL)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWNGRADE_SQL)
