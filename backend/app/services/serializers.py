"""Convert ORM objects into API response models.

Public serializers only ever include approved images of published products.
Staff serializers use short-lived signed URLs so private uploads stay private.
"""
from ..core.enums import AvailabilityState, ImageKind, ImageStatus
from ..core.storage import public_media_path, signed_media_path
from ..models import Enquiry, Product, ProductImage, ProductReview, User
from ..schemas.catalog import CategoryOut, ColorOut, MaterialOut, TagOut
from ..schemas.common import UserRef
from ..schemas.engagement import EnquiryItemOut, EnquiryOut
from .availability import product_state, variant_states
from ..schemas.product import (
    ImagePublic,
    ImageStaff,
    ProductCard,
    ProductDetail,
    ProductStaffListItem,
    ReviewEntry,
    VariantPublic,
    VariantStaff,
)


def _f(v):
    return float(v) if v is not None else None


def user_ref(u: User | None) -> UserRef | None:
    return UserRef(id=u.id, full_name=u.full_name, email=u.email) if u else None


# ---------------- images ----------------
def public_images(p: Product) -> list[ProductImage]:
    """Approved originals first (in chosen order), then approved AI previews."""
    imgs = [i for i in p.images if i.status == ImageStatus.APPROVED]
    return sorted(imgs, key=lambda i: (i.kind != ImageKind.ORIGINAL, i.sort_order, i.id))


def image_public(img: ProductImage) -> ImagePublic:
    return ImagePublic(
        id=img.id,
        url=public_media_path(img.storage_key),
        thumb_url=public_media_path(img.thumb_key),
        kind=img.kind,
        is_ai=img.kind == ImageKind.AI_GENERATED,
        alt_text=img.alt_text,
        width=img.width,
        height=img.height,
    )


def image_staff(img: ProductImage) -> ImageStaff:
    return ImageStaff(
        id=img.id,
        url=signed_media_path(img.storage_key),
        thumb_url=signed_media_path(img.thumb_key),
        kind=img.kind,
        status=img.status,
        alt_text=img.alt_text,
        sort_order=img.sort_order,
        width=img.width,
        height=img.height,
        file_size=img.file_size,
        original_filename=img.original_filename,
        uploaded_by_id=img.uploaded_by_id,
        created_at=img.created_at,
        upload_key=img.upload_key,
    )


# ---------------- products (public) ----------------
def product_card(p: Product) -> ProductCard:
    imgs = public_images(p)
    originals = [i for i in imgs if i.kind == ImageKind.ORIGINAL]
    ai = [i for i in imgs if i.kind == ImageKind.AI_GENERATED]
    first = originals[0] if originals else (imgs[0] if imgs else None)
    hover = originals[1] if len(originals) > 1 else (ai[0] if ai else None)
    return ProductCard(
        id=p.id,
        name=p.name,
        slug=p.slug,
        price=float(p.price),
        compare_at_price=_f(p.compare_at_price),
        currency=p.currency,
        availability=p.availability,
        is_featured=p.is_featured,
        weave_type=p.weave_type,
        category=CategoryOut.model_validate(p.category) if p.category else None,
        material=MaterialOut.model_validate(p.material) if p.material else None,
        primary_color=ColorOut.model_validate(p.primary_color) if p.primary_color else None,
        image=image_public(first) if first else None,
        hover_image=image_public(hover) if hover else None,
        has_ai_preview=bool(ai),
        published_at=p.published_at,
        media_published_at=p.media_published_at,
        availability_state=product_state(p).value,
    )


def product_detail(p: Product) -> ProductDetail:
    card = product_card(p)
    vstates = variant_states(p)
    verified = p.handloom_verified
    return ProductDetail(
        **card.model_dump(),
        sku=p.sku,
        short_description=p.short_description,
        description=p.description,
        pattern=p.pattern,
        occasion=p.occasion,
        region=p.region if verified else None,  # origin claims only when verified
        border_type=p.border_type,
        pallu_details=p.pallu_details,
        zari_details=p.zari_details,
        length_m=_f(p.length_m),
        width_m=_f(p.width_m),
        has_blouse_piece=p.has_blouse_piece,
        blouse_description=p.blouse_description,
        care_instructions=p.care_instructions,
        handloom_verified=verified,
        artisan_info=p.artisan_info if verified else None,
        # Kept for older clients; derived from stock balances, never from stock_quantity.
        limited_availability=card.availability_state == AvailabilityState.LIMITED,
        secondary_colors=[ColorOut.model_validate(c) for c in p.secondary_colors],
        tags=[TagOut.model_validate(t) for t in p.tags],
        images=[image_public(i) for i in public_images(p)],
        variants=[
            VariantPublic(
                id=v.id,
                name=v.name,
                sku=v.sku,
                color=ColorOut.model_validate(v.color) if v.color else None,
                price=float(v.price_override if v.price_override is not None else p.price),
                availability=v.availability,
                image_id=v.image_id,
                availability_state=vstates[v.id].value,
            )
            for v in p.variants
        ],
    )


# ---------------- products (staff) ----------------
def product_staff_list_item(p: Product) -> ProductStaffListItem:
    originals = [i for i in p.images if i.kind == ImageKind.ORIGINAL and i.status != ImageStatus.REJECTED]
    return ProductStaffListItem(
        id=p.id,
        sku=p.sku,
        name=p.name,
        slug=p.slug,
        status=p.status,
        price=float(p.price),
        availability=p.availability,
        category=p.category.name if p.category else None,
        thumb_url=signed_media_path(originals[0].thumb_key) if originals else None,
        image_count=len(originals),
        created_by=user_ref(p.created_by),
        submitted_by=user_ref(p.submitted_by),
        submitted_at=p.submitted_at,
        updated_at=p.updated_at,
        rejection_reason=p.rejection_reason,
    )


def variant_staff(v) -> VariantStaff:
    return VariantStaff(
        id=v.id,
        name=v.name,
        sku=v.sku,
        color_id=v.color_id,
        price_override=_f(v.price_override),
        availability=v.availability,
        image_id=v.image_id,
    )


def review_entry(r: ProductReview) -> ReviewEntry:
    return ReviewEntry(
        id=r.id,
        action=r.action,
        from_status=r.from_status,
        to_status=r.to_status,
        comment=r.comment,
        author=user_ref(r.author),
        created_at=r.created_at,
    )


# ---------------- enquiries ----------------
def enquiry_out(e: Enquiry) -> EnquiryOut:
    return EnquiryOut(
        id=e.id,
        reference=e.reference,
        enquiry_type=e.enquiry_type,
        business_name=e.business_name,
        quoted_amount=e.quoted_amount,
        quote_valid_until=e.quote_valid_until,
        name=e.name,
        email=e.email,
        phone=e.phone,
        city=e.city,
        message=e.message,
        channel=e.channel,
        status=e.status,
        staff_notes=e.staff_notes,
        handled_by=user_ref(e.handled_by),
        customer_id=e.customer_id,
        items=[
            EnquiryItemOut(
                product_id=i.product_id,
                product_name=i.product_name,
                product_sku=i.product_sku,
                product_slug=i.product_slug,
                variant_name=i.variant_name,
                quantity=i.quantity,
                price_at_enquiry=i.price_at_enquiry,
            )
            for i in e.items
        ],
        created_at=e.created_at,
        updated_at=e.updated_at,
    )
