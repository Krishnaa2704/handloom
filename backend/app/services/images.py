"""Product image upload, ordering, review and deletion."""
import hashlib

from fastapi import Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import audit
from ..core.config import get_settings
from ..core.enums import ImageKind, ImageStatus, ProductStatus as S
from ..core.errors import AppError, conflict, forbidden, not_found
from ..core.security import CurrentUser
from ..core.storage import get_storage
from ..models import Product, ProductImage, ProductVariant
from ..schemas.product import ImageReorder, ImageUpdate
from . import freshness
from .workflow import ensure_can_edit

MAX_IMAGES_PER_PRODUCT = 20


async def read_limited(upload: UploadFile) -> bytes:
    """Read an upload without ever holding more than the size limit in memory."""
    limit = get_settings().max_upload_bytes
    chunks, size = [], 0
    while chunk := await upload.read(1024 * 256):
        size += len(chunk)
        if size > limit:
            raise AppError(413, "file_too_large", f"Images must be {get_settings().max_upload_mb} MB or smaller")
        chunks.append(chunk)
    return b"".join(chunks)


async def upload_images(
    db: Session, p: Product, files: list[UploadFile], actor: CurrentUser, request: Request | None
) -> list[ProductImage]:
    ensure_can_edit(actor, p)
    if not files:
        raise AppError(422, "no_files", "Choose at least one image")
    existing = [i for i in p.images if i.kind == ImageKind.ORIGINAL]
    if len(existing) + len(files) > MAX_IMAGES_PER_PRODUCT:
        raise AppError(422, "too_many_images", f"A product can have at most {MAX_IMAGES_PER_PRODUCT} photos")
    storage = get_storage()
    checksums = {i.checksum for i in p.images}
    next_order = max((i.sort_order for i in p.images), default=-1) + 1
    created, stored_keys = [], []
    try:
        for f in files:
            data = await read_limited(f)
            stored = storage.save_upload(data, f.content_type, f.filename, keep_original=get_settings().keep_originals)
            stored_keys += stored.keys
            if stored.checksum in checksums:
                raise conflict(f"{stored.original_filename or 'This image'} is already attached to this product", "duplicate_image")
            checksums.add(stored.checksum)
            img = ProductImage(
                product_id=p.id,
                kind=ImageKind.ORIGINAL.value,
                # Admin uploads are trusted; worker uploads wait for review.
                status=(ImageStatus.APPROVED if actor.is_admin else ImageStatus.PENDING).value,
                storage_key=stored.storage_key,
                thumb_key=stored.thumb_key,
                original_key=stored.original_key,
                original_filename=stored.original_filename,
                content_type=stored.content_type,
                file_size=stored.file_size,
                width=stored.width,
                height=stored.height,
                checksum=stored.checksum,
                sort_order=next_order,
                alt_text=f"{p.name} – photo {next_order + 1}",
                uploaded_by_id=actor.id,
            )
            next_order += 1
            if img.status == ImageStatus.APPROVED:
                freshness.on_image_approved(p, img)
            db.add(img)
            created.append(img)
        db.flush()
        audit.record(db, actor_id=actor.id, action="image.upload", entity_type="product", entity_id=p.id,
                     details={"image_ids": [i.id for i in created]}, request=request)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(*stored_keys)
        raise
    for img in created:
        db.refresh(img)
    return created


def _by_upload_key(db: Session, product_id: int, key: str) -> ProductImage | None:
    return db.scalar(select(ProductImage).where(ProductImage.product_id == product_id, ProductImage.upload_key == key))


def _replay(img: ProductImage, data: bytes) -> ProductImage:
    if img.checksum != hashlib.sha256(data).hexdigest():
        raise conflict("This upload key was already used for a different photo", "upload_key_reused")
    return img


async def upload_one(
    db: Session, p: Product, upload: UploadFile, actor: CurrentUser, request: Request | None,
    upload_key: str | None = None,
) -> tuple[ProductImage, bool]:
    """Store one photo. Returns (image, created).

    With an upload key (the client's Idempotency-Key) a retry after a lost response
    returns the photo stored the first time instead of adding a copy. The product
    row is locked so concurrent attempts for the same product run one at a time.
    """
    data = await read_limited(upload)
    db.execute(select(Product.id).where(Product.id == p.id).with_for_update())
    db.refresh(p)
    if upload_key and (existing := _by_upload_key(db, p.id, upload_key)) is not None:
        return _replay(existing, data), False
    ensure_can_edit(actor, p)
    originals = [i for i in p.images if i.kind == ImageKind.ORIGINAL]
    if len(originals) >= MAX_IMAGES_PER_PRODUCT:
        raise AppError(422, "too_many_images", f"A product can have at most {MAX_IMAGES_PER_PRODUCT} photos")
    if hashlib.sha256(data).hexdigest() in {i.checksum for i in p.images}:
        raise conflict(f"{upload.filename or 'This image'} is already attached to this product", "duplicate_image")
    storage = get_storage()
    stored = storage.save_upload(data, upload.content_type, upload.filename, keep_original=get_settings().keep_originals)
    order = max((i.sort_order for i in p.images), default=-1) + 1
    img = ProductImage(
        product_id=p.id, kind=ImageKind.ORIGINAL.value,
        status=(ImageStatus.APPROVED if actor.is_admin else ImageStatus.PENDING).value,
        storage_key=stored.storage_key, thumb_key=stored.thumb_key, original_key=stored.original_key,
        original_filename=stored.original_filename,
        content_type=stored.content_type, file_size=stored.file_size, width=stored.width, height=stored.height,
        checksum=stored.checksum, sort_order=order, alt_text=f"{p.name} – photo {order + 1}",
        uploaded_by_id=actor.id, upload_key=upload_key,
    )
    try:
        if img.status == ImageStatus.APPROVED:
            freshness.on_image_approved(p, img)
        db.add(img)
        db.flush()
        audit.record(db, actor_id=actor.id, action="image.upload", entity_type="product", entity_id=p.id,
                     details={"image_ids": [img.id], "upload_key": upload_key}, request=request)
        db.commit()
    except IntegrityError:
        db.rollback()
        storage.delete(*stored.keys)
        winner = _by_upload_key(db, p.id, upload_key) if upload_key else None
        if winner is None:
            raise
        return _replay(winner, data), False
    except Exception:
        db.rollback()
        storage.delete(*stored.keys)
        raise
    db.refresh(img)
    return img, True


def get_image(db: Session, image_id: int) -> ProductImage:
    img = db.get(ProductImage, image_id)
    if img is None:
        raise not_found("Image")
    return img


def update_image(db: Session, img: ProductImage, data: ImageUpdate, actor: CurrentUser, request: Request | None) -> ProductImage:
    p = img.product
    ensure_can_edit(actor, p)
    if data.alt_text is not None:
        img.alt_text = data.alt_text.strip() or None
    if data.status is not None and data.status != img.status:
        if not actor.is_admin:
            raise forbidden("Only admins can approve or hide photos")
        if img.kind == ImageKind.AI_GENERATED:
            raise AppError(409, "use_ai_review", "Review AI previews from the AI queue")
        if (
            p.status == S.PUBLISHED
            and img.status == ImageStatus.APPROVED
            and img.kind == ImageKind.ORIGINAL
            and not freshness.has_other_public_original(p, img)
        ):
            raise AppError(409, "last_public_image", "A published saree needs at least one approved photo. Unpublish it first.")
        img.status = data.status
        if img.status == ImageStatus.APPROVED:
            freshness.on_image_approved(p, img)
    audit.record(db, actor_id=actor.id, action="image.update", entity_type="image", entity_id=img.id,
                 details=data.model_dump(exclude_none=True), request=request)
    db.commit()
    db.refresh(img)
    return img


def reorder_images(db: Session, p: Product, data: ImageReorder, actor: CurrentUser, request: Request | None) -> Product:
    ensure_can_edit(actor, p)
    by_id = {i.id: i for i in p.images}
    if set(data.image_ids) - set(by_id):
        raise AppError(422, "invalid_images", "Some images don't belong to this product")
    for order, iid in enumerate(data.image_ids):
        by_id[iid].sort_order = order
    tail = len(data.image_ids)
    for img in sorted(p.images, key=lambda i: i.sort_order):
        if img.id not in data.image_ids:
            img.sort_order = tail
            tail += 1
    audit.record(db, actor_id=actor.id, action="image.reorder", entity_type="product", entity_id=p.id,
                 details={"order": data.image_ids}, request=request)
    db.commit()
    db.refresh(p)
    return p


def delete_image(db: Session, img: ProductImage, actor: CurrentUser, request: Request | None) -> None:
    p = img.product
    ensure_can_edit(actor, p)
    if not actor.is_admin and img.uploaded_by_id != actor.id:
        raise forbidden("You can only remove photos you uploaded")
    if p.status == S.PUBLISHED and img.status == ImageStatus.APPROVED and img.kind == ImageKind.ORIGINAL:
        remaining = db.scalar(
            select(func.count(ProductImage.id)).where(
                ProductImage.product_id == p.id,
                ProductImage.kind == ImageKind.ORIGINAL.value,
                ProductImage.status == ImageStatus.APPROVED.value,
                ProductImage.id != img.id,
            )
        )
        if not remaining:
            raise AppError(409, "last_public_image", "A published saree needs at least one approved photo. Unpublish it first.")
    for v in db.scalars(select(ProductVariant).where(ProductVariant.image_id == img.id)):
        v.image_id = None
    keys = img.stored_keys
    audit.record(db, actor_id=actor.id, action="image.delete", entity_type="image", entity_id=img.id,
                 details={"product_id": p.id, "kind": img.kind}, request=request)
    db.delete(img)
    db.commit()
    get_storage().delete(*keys)
