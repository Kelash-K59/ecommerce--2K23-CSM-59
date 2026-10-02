from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import require_admin
from app.errors import ApiError
from app.models import Product, Sku, Variant
from app.schemas import ProductCreate, ProductOut, ProductPatch

router = APIRouter(prefix="/api/v1/admin/products", tags=["admin: products"], dependencies=[Depends(require_admin)])

WITH_TREE = (selectinload(Product.variants).selectinload(Variant.skus),)


def _load(db: Session, product_id: int) -> Product:
    db.expire_all()
    obj = db.scalar(select(Product).where(Product.id == product_id).options(*WITH_TREE))
    if obj is None:
        raise ApiError(404, "NOT_FOUND", "Product not found")
    return obj


@router.post("", status_code=201, response_model=ProductOut)
def create_product(body: ProductCreate, db: Session = Depends(get_db)):
    obj = Product(**body.model_dump(), status="draft")
    db.add(obj)
    db.commit()
    return _load(db, obj.id)


@router.get("")
def list_products(db: Session = Depends(get_db)):
    rows = db.scalars(select(Product).options(*WITH_TREE).order_by(Product.id)).all()
    return {"data": [ProductOut.model_validate(r).model_dump(mode="json") for r in rows]}


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    return _load(db, product_id)


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductPatch, db: Session = Depends(get_db)):
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not data:
        raise ApiError(422, "VALIDATION_ERROR", "No updatable fields supplied")
    obj = db.get(Product, product_id, with_for_update=True)
    if obj is None:
        raise ApiError(404, "NOT_FOUND", "Product not found")

    # A published (active) product must have at least one sellable SKU.
    if data.get("status") == "active":
        active = db.scalar(
            select(func.count(Sku.id)).join(Variant, Variant.id == Sku.variant_id)
            .where(Variant.product_id == product_id, Sku.is_active.is_(True))
        )
        if not active:
            raise ApiError(422, "PRODUCT_NOT_SELLABLE", "An active product needs at least one active SKU")

    for key, value in data.items():
        setattr(obj, key, value)
    db.commit()
    return _load(db, product_id)


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    obj = db.get(Product, product_id)
    if obj is None:
        raise ApiError(404, "NOT_FOUND", "Product not found")
    db.delete(obj)  # DB cascades to variants/SKUs; blocked (409) once order_items reference them
    db.commit()
    return Response(status_code=204)
