from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.errors import ApiError
from app.models import Category
from app.schemas import CategoryCreate, CategoryOut, CategoryPatch

router = APIRouter(prefix="/api/v1/admin/categories", tags=["admin: categories"], dependencies=[Depends(require_admin)])

DESCENDANTS = """
WITH RECURSIVE d AS (
  SELECT id FROM categories WHERE id = :id
  UNION ALL SELECT c.id FROM categories c JOIN d ON c.parent_id = d.id)
"""


def _get(db: Session, category_id: int, lock: bool = False) -> Category:
    obj = db.get(Category, category_id, with_for_update=lock)
    if obj is None:
        raise ApiError(404, "NOT_FOUND", "Category not found")
    return obj


@router.post("", status_code=201, response_model=CategoryOut)
def create_category(body: CategoryCreate, db: Session = Depends(get_db)):
    obj = Category(**body.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("")
def category_tree(db: Session = Depends(get_db)):
    rows = db.scalars(select(Category).order_by(Category.name)).all()
    nodes = {r.id: {**CategoryOut.model_validate(r).model_dump(mode="json"), "children": []} for r in rows}
    roots = []
    for r in rows:
        if r.parent_id and r.parent_id in nodes:
            nodes[r.parent_id]["children"].append(nodes[r.id])
        else:
            roots.append(nodes[r.id])
    return {"data": roots}


@router.patch("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, body: CategoryPatch, db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise ApiError(422, "VALIDATION_ERROR", "No updatable fields supplied")
    obj = _get(db, category_id, lock=True)

    new_parent = data.get("parent_id")
    if new_parent:
        cyc = db.execute(
            text(DESCENDANTS + "SELECT 1 FROM d WHERE id = :parent"), {"id": category_id, "parent": new_parent}
        ).first()
        if cyc:
            raise ApiError(422, "CATEGORY_CYCLE", "A category cannot be moved under itself or its own descendant")

    if data.get("is_active") is True:
        parent_id = data["parent_id"] if "parent_id" in data else obj.parent_id
        if parent_id:
            parent = db.get(Category, parent_id)
            if parent is not None and not parent.is_active:
                raise ApiError(422, "PARENT_INACTIVE", "Cannot activate a category whose parent is inactive")

    for key, value in data.items():
        if value is None and key != "parent_id":
            continue  # null only means something for parent_id (move to root)
        setattr(obj, key, value)
    db.flush()

    # Deactivating a parent deactivates the whole subtree in the same transaction.
    if data.get("is_active") is False:
        db.execute(
            text(DESCENDANTS + "UPDATE categories SET is_active = false, updated_at = now() "
                 "WHERE id IN (SELECT id FROM d) AND is_active"),
            {"id": category_id},
        )
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    obj = _get(db, category_id)
    db.delete(obj)  # FK RESTRICT -> 409 IN_USE when children or products reference it
    db.commit()
    return Response(status_code=204)
