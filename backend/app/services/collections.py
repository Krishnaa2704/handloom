"""Public collection lookups (fabric and occasion pages) and the sitemap feed.

Only published products count. Occasions are free text on products, so they are
grouped by slug and every stored spelling is returned for filtering.
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.enums import ImageKind, ImageStatus, ProductStatus as S
from ..core.errors import not_found
from ..core.storage import public_media_path
from ..core.text import slugify
from ..models import Category, Material, Product, ProductImage
from ..schemas.catalog import MaterialOut
from ..schemas.site import MaterialWithCount, OccasionDetail, SitemapData, SitemapEntry

SITEMAP_PRODUCT_LIMIT = 45000  # one sitemap file holds at most 50,000 URLs

_published = Product.status == S.PUBLISHED.value


def _occasion_groups(db: Session) -> list[tuple[OccasionDetail, datetime | None]]:
    rows = db.execute(
        select(Product.occasion, func.count(Product.id), func.max(Product.updated_at))
        .where(_published, Product.occasion.is_not(None))
        .group_by(Product.occasion)
    ).all()
    groups: dict[str, list[tuple[str, int, datetime | None]]] = {}
    for raw, count, updated in rows:
        name = (raw or "").strip()
        if name:
            groups.setdefault(slugify(name, 100), []).append((raw, count, updated))
    out = []
    for slug, items in groups.items():
        items.sort(key=lambda x: (-x[1], x[0]))
        detail = OccasionDetail(slug=slug, name=items[0][0].strip(), count=sum(c for _, c, _ in items),
                                values=[raw for raw, _, _ in items if "," not in raw])
        out.append((detail, _latest(*(u for _, _, u in items))))
    out.sort(key=lambda o: o[0].name.lower())
    return out


def occasions(db: Session) -> list[OccasionDetail]:
    return [o for o, _ in _occasion_groups(db)]


def occasion(db: Session, slug: str) -> OccasionDetail:
    for o in occasions(db):
        if o.slug == slug:
            return o
    raise not_found("Occasion")


def material_detail(db: Session, slug: str) -> MaterialWithCount:
    m = db.scalar(select(Material).where(Material.slug == slug, Material.is_active.is_(True)))
    if m is None:
        raise not_found("Fabric")
    count = db.scalar(select(func.count(Product.id)).where(_published, Product.material_id == m.id)) or 0
    return MaterialWithCount(**MaterialOut.model_validate(m).model_dump(), product_count=count)


def _latest(*values: datetime | None) -> datetime | None:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def sitemap_data(db: Session) -> SitemapData:
    products = db.execute(
        select(Product.id, Product.slug, Product.updated_at, Product.published_at, Product.media_published_at)
        .where(_published)
        .order_by(Product.published_at.desc().nulls_last(), Product.id.desc())
        .limit(SITEMAP_PRODUCT_LIMIT)
    ).all()
    first_image: dict[int, str] = {}
    for pid, key in db.execute(
        select(ProductImage.product_id, ProductImage.storage_key)
        .join(Product, Product.id == ProductImage.product_id)
        .where(_published, ProductImage.kind == ImageKind.ORIGINAL.value, ProductImage.status == ImageStatus.APPROVED.value)
        .order_by(ProductImage.product_id, ProductImage.sort_order, ProductImage.id)
    ):
        first_image.setdefault(pid, key)

    def grouped(model, fk):
        return [
            SitemapEntry(slug=slug, last_modified=_latest(own, newest))
            for slug, own, newest in db.execute(
                select(model.slug, model.updated_at, func.max(Product.updated_at))
                .join(Product, fk == model.id)
                .where(_published, model.is_active.is_(True))
                .group_by(model.id)
                .order_by(model.slug)
            )
        ]

    return SitemapData(
        products=[
            SitemapEntry(slug=slug, last_modified=_latest(updated, published, media),
                         image=public_media_path(first_image[pid]) if pid in first_image else None)
            for pid, slug, updated, published, media in products
        ],
        categories=grouped(Category, Product.category_id),
        materials=grouped(Material, Product.material_id),
        occasions=[SitemapEntry(slug=o.slug, last_modified=last) for o, last in _occasion_groups(db)],
    )
