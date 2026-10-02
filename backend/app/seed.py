"""Reproducible demo data:  python -m app.seed   (safe to re-run; resets catalog tables)."""
import os

from sqlalchemy import select, text

from app.database import SessionLocal
from app.models import Category, Product, Sku, User, Variant
from app.security import hash_password


def seed(db) -> None:
    db.execute(text("TRUNCATE assets, skus, variants, products, categories RESTART IDENTITY CASCADE"))

    def cat(name, slug, parent=None):
        c = Category(name=name, slug=slug, parent_id=parent)
        db.add(c)
        db.flush()
        return c.id

    def product(name, slug, description, category_id, status):
        p = Product(name=name, slug=slug, description=description, category_id=category_id, status=status)
        db.add(p)
        db.flush()
        return p.id

    def sku(product_id, options, code, price_minor, stock):
        v = Variant(product_id=product_id, option_values=options)
        db.add(v)
        db.flush()
        db.add(Sku(variant_id=v.id, sku_code=code, price_minor=price_minor, stock_quantity=stock))

    # Category tree: 2 levels
    clothing = cat("Clothing", "clothing")
    tshirts = cat("T-Shirts", "t-shirts", clothing)
    home = cat("Home & Kitchen", "home-kitchen")
    mugs = cat("Mugs", "mugs", home)

    # Product 1: multiple variants. White/L is intentionally NOT created (unavailable combination).
    tee = product("Classic Cotton Tee", "classic-cotton-tee", "Soft 100% cotton crew-neck tee.", tshirts, "active")
    sku(tee, {"color": "Black", "size": "M"}, "TEE-BLK-M", 150000, 25)
    sku(tee, {"color": "Black", "size": "L"}, "TEE-BLK-L", 150000, 0)  # out of stock, still active
    sku(tee, {"color": "White", "size": "M"}, "TEE-WHT-M", 140000, 12)  # different price

    # Product 2: no options -> single default variant
    mug = product("Ceramic Mug 350ml", "ceramic-mug-350ml", "Dishwasher-safe ceramic mug.", mugs, "active")
    sku(mug, {}, "MUG-350", 80000, 40)

    # Product 3: draft without any SKU (allowed for drafts)
    product("Hardcover Notebook A5", "hardcover-notebook-a5", "Coming soon.", home, "draft")

    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if not email or not password:
        raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD in .env")
    user = db.scalar(select(User).where(User.email.ilike(email)))
    if user is None:
        db.add(User(email=email, password_hash=hash_password(password), role="admin"))
    else:
        user.password_hash, user.role = hash_password(password), "admin"
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed(session)
    print("Seed complete: 4 categories, 3 products, 4 SKUs, 1 admin user")
