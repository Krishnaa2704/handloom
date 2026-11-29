"""Categories, materials and colours."""
from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.errors import conflict, not_found
from ..core.security import CurrentUser
from ..core.text import slugify
from ..models import Category, Color, Material, Product

MODELS = {"categories": (Category, "category_id"), "materials": (Material, "material_id"), "colors": (Color, "primary_color_id")}


def list_items(db: Session, kind: str, include_inactive: bool):
    model, _ = MODELS[kind]
    stmt = select(model)
    if not include_inactive:
        stmt = stmt.where(model.is_active.is_(True))
    order = (model.sort_order, model.name) if model is Category else (model.name,)
    return list(db.scalars(stmt.order_by(*order)))


def create_item(db: Session, kind: str, data, actor: CurrentUser, request: Request):
    model, _ = MODELS[kind]
    slug = slugify(data.name, 100)
    if db.scalar(select(model.id).where((func.lower(model.name) == data.name.lower()) | (model.slug == slug))):
        raise conflict(f"'{data.name}' already exists", "duplicate_name")
    item = model(**data.model_dump(), slug=slug)
    db.add(item)
    db.flush()
    audit.record(db, actor_id=actor.id, action=f"{kind}.create", entity_type=kind, entity_id=item.id,
                 details=data.model_dump(), request=request)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, kind: str, item_id: int, data, actor: CurrentUser, request: Request):
    model, _ = MODELS[kind]
    item = db.get(model, item_id)
    if item is None:
        raise not_found(kind[:-1].capitalize())
    slug = slugify(data.name, 100)
    clash = db.scalar(
        select(model.id).where(((func.lower(model.name) == data.name.lower()) | (model.slug == slug)), model.id != item_id)
    )
    if clash:
        raise conflict(f"'{data.name}' already exists", "duplicate_name")
    for k, v in data.model_dump().items():
        setattr(item, k, v)
    item.slug = slug
    audit.record(db, actor_id=actor.id, action=f"{kind}.update", entity_type=kind, entity_id=item.id,
                 details=data.model_dump(), request=request)
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, kind: str, item_id: int, actor: CurrentUser, request: Request) -> None:
    model, fk = MODELS[kind]
    item = db.get(model, item_id)
    if item is None:
        raise not_found(kind[:-1].capitalize())
    used = db.scalar(select(func.count(Product.id)).where(getattr(Product, fk) == item_id))
    if used:
        raise conflict(
            f"{used} product(s) use '{item.name}'. Mark it inactive instead, or move those products first.",
            "in_use",
            {"product_count": used},
        )
    audit.record(db, actor_id=actor.id, action=f"{kind}.delete", entity_type=kind, entity_id=item.id,
                 details={"name": item.name}, request=request)
    db.delete(item)
    db.commit()
