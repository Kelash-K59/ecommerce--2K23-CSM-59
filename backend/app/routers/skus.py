import json

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.errors import ApiError
from app.models import Product, Sku, Variant
from app.schemas import SkuCreate, SkuOut, SkuPatch

router = APIRouter(prefix="/api/v1/admin", tags=["admin: SKUs"], dependencies=[Depends(require_admin)])


def _keys(options: dict) -> str:
    return "|".join(sorted(options))


def _assert_not_last_active_sku(db: Session, sku: Sku) -> None:
    """An active product must keep at least one active SKU."""
    product = db.scalar(select(Product).join(Variant, Variant.product_id == Product.id).where(Variant.id == sku.variant_id))
    if product.status != "active" or not sku.is_active:
        return
    others = db.scalar(
        select(func.count(Sku.id)).join(Variant, Variant.id == Sku.variant_id)
        .where(Variant.product_id == product.id, Sku.is_active.is_(True), Sku.id != sku.id)
    )
    if not others:
        raise ApiError(422, "PRODUCT_NOT_SELLABLE", "Cannot remove the last active SKU of an active product")


@router.post("/products/{product_id}/skus", status_code=201, response_model=SkuOut)
def create_sku(product_id: int, body: SkuCreate, db: Session = Depends(get_db)):
    product = db.get(Product, product_id, with_for_update=True)
    if product is None:
        raise ApiError(404, "NOT_FOUND", "Product not found")

    if body.variant_id is not None:
        variant = db.get(Variant, body.variant_id)
        if variant is None or variant.product_id != product_id:
            raise ApiError(422, "INVALID_REFERENCE", "variant_id does not belong to this product")
        variant_id = variant.id
    else:
        options = body.options or {}
        # Valid combinations only: every variant of a product uses the same option names.
        existing = db.scalars(select(Variant.option_values).where(Variant.product_id == product_id)).all()
        if any(_keys(o) != _keys(options) for o in existing):
            raise ApiError(422, "INVALID_COMBINATION", "Option names must match the product's existing variants")
        # Reuse the variant for this exact combination, or create it together with its SKU
        # (a combination without a SKU is never stored).
        found = db.execute(
            text("SELECT id FROM variants WHERE product_id = :p AND option_values = CAST(:o AS jsonb)"),
            {"p": product_id, "o": json.dumps(options)},
        ).scalar()
        if found is None:
            variant = Variant(product_id=product_id, option_values=options)
            db.add(variant)
            db.flush()
            found = variant.id
        variant_id = found

    sku = Sku(
        variant_id=variant_id, sku_code=body.sku_code, price_minor=body.price_minor,
        stock_quantity=body.stock_quantity, is_active=body.is_active,
    )
    db.add(sku)
    db.commit()
    db.refresh(sku)
    return sku


@router.patch("/skus/{sku_id}", response_model=SkuOut)
def update_sku(sku_id: int, body: SkuPatch, db: Session = Depends(get_db)):
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not data:
        raise ApiError(422, "VALIDATION_ERROR", "No updatable fields supplied")
    sku = db.get(Sku, sku_id, with_for_update=True)
    if sku is None:
        raise ApiError(404, "NOT_FOUND", "SKU not found")
    if data.get("is_active") is False:
        _assert_not_last_active_sku(db, sku)
    for key, value in data.items():
        setattr(sku, key, value)
    db.commit()
    db.refresh(sku)
    return sku


@router.delete("/skus/{sku_id}", status_code=204)
def delete_sku(sku_id: int, db: Session = Depends(get_db)):
    sku = db.get(Sku, sku_id)
    if sku is None:
        raise ApiError(404, "NOT_FOUND", "SKU not found")
    _assert_not_last_active_sku(db, sku)
    db.delete(sku)  # blocked (409) once order_items reference it
    db.commit()
    return Response(status_code=204)
