"""Helpers shared by admin and worker routes."""
from fastapi import Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.assistant import analyse
from ..core.security import CurrentUser
from ..models import Product, ProductReview
from ..schemas.product import ImageReorder, ImageUpdate, ProductStaff
from ..services import images as image_svc
from ..services import workflow
from ..services.serializers import image_staff, review_entry, user_ref, variant_staff


def staff_view(db: Session, p: Product, actor: CurrentUser) -> ProductStaff:
    reviews = db.scalars(
        select(ProductReview).where(ProductReview.product_id == p.id).order_by(ProductReview.created_at.desc(), ProductReview.id.desc())
    ).all()
    images = p.images
    if not actor.is_admin:
        # Workers see their originals and any AI previews already approved.
        images = [i for i in images if i.kind == "original" or i.status == "approved"]
    return ProductStaff(
        id=p.id, sku=p.sku, name=p.name, slug=p.slug, status=p.status,
        short_description=p.short_description, description=p.description,
        price=float(p.price), compare_at_price=float(p.compare_at_price) if p.compare_at_price is not None else None,
        currency=p.currency, availability=p.availability, stock_quantity=p.stock_quantity, is_featured=p.is_featured,
        category_id=p.category_id, material_id=p.material_id, primary_color_id=p.primary_color_id,
        secondary_color_ids=[c.id for c in p.secondary_colors], tags=[t.name for t in p.tags],
        pattern=p.pattern, occasion=p.occasion, region=p.region, search_keywords=p.search_keywords,
        weave_type=p.weave_type, border_type=p.border_type, pallu_details=p.pallu_details, zari_details=p.zari_details,
        length_m=float(p.length_m) if p.length_m is not None else None,
        width_m=float(p.width_m) if p.width_m is not None else None,
        has_blouse_piece=p.has_blouse_piece, blouse_description=p.blouse_description,
        care_instructions=p.care_instructions, handloom_verified=p.handloom_verified, artisan_info=p.artisan_info,
        images=[image_staff(i) for i in images],
        variants=[variant_staff(v) for v in p.variants],
        created_by=user_ref(p.created_by), submitted_by=user_ref(p.submitted_by),
        submitted_at=p.submitted_at, reviewed_at=p.reviewed_at, approved_at=p.approved_at,
        rejection_reason=p.rejection_reason, published_at=p.published_at, archived_at=p.archived_at,
        created_at=p.created_at, updated_at=p.updated_at,
        reviews=[review_entry(r) for r in reviews],
        allowed_actions=workflow.allowed_actions(actor, p),
        can_edit=workflow.can_edit(actor, p),
        completeness=workflow.completeness_issues(p),
    )


async def upload(db, p, files: list[UploadFile], actor, request: Request):
    await image_svc.upload_images(db, p, files, actor, request)
    db.refresh(p)
    return staff_view(db, p, actor)


def update_image(db, image_id: int, data: ImageUpdate, actor, request):
    img = image_svc.get_image(db, image_id)
    return image_staff(image_svc.update_image(db, img, data, actor, request))


def reorder(db, p, data: ImageReorder, actor, request):
    image_svc.reorder_images(db, p, data, actor, request)
    return staff_view(db, p, actor)


def assist(p: Product):
    return analyse(p)
