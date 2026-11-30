"""Public storefront API. Only published products and approved images are exposed."""
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.customer_auth import CurrentCustomer, optional_customer
from ..core.enums import ImageStatus, ProductStatus as S
from ..core.errors import not_found
from ..core.ratelimit import client_ip, limiter
from ..core.storage import get_storage, public_media_path, verify_signature
from ..database import get_db
from ..models import Product, ProductImage
from ..schemas.catalog import CategoryWithCount, ColorOut, Facets, MaterialOut
from ..schemas.common import Message, Page
from ..schemas.engagement import EnquiryCreate, EnquiryCreated, NewsletterIn
from ..schemas.site import PublicSiteInfo
from ..schemas.product import ProductCard, ProductDetail, SearchSuggestion
from ..services import catalog as catalog_svc
from ..services import enquiries as enquiry_svc
from ..services import homepage as homepage_svc
from ..services import site_settings as site_svc
from ..services import availability
from ..services import products as product_svc
from ..services.serializers import product_card, product_detail, public_images

router = APIRouter(tags=["Storefront"])

SortParam = Literal["newest", "recently_updated", "whats_new", "price_asc", "price_desc", "featured", "name"]


def _list(db, page, page_size, sort, **filters) -> Page[ProductCard]:
    stmt = product_svc.public_query(**filters)
    stmt, order = availability.apply_sold_out_policy(db, stmt, product_svc.SORTS[sort])
    rows, total = product_svc.paginate(db, stmt, page, page_size, order)
    return Page[ProductCard](
        items=[product_card(p) for p in rows], total=total, page=page, page_size=page_size,
        pages=product_svc.pages(total, page_size),
    )


@router.get("/products", response_model=Page[ProductCard])
@router.get("/products/", response_model=Page[ProductCard], include_in_schema=False)
def list_products(
    q: str | None = Query(None, max_length=100, description="Search text"),
    category: str | None = Query(None, description="Comma-separated category slugs"),
    material: str | None = Query(None, description="Comma-separated material slugs"),
    color: str | None = Query(None, description="Comma-separated colour slugs"),
    occasion: str | None = Query(None),
    availability: str | None = Query(None, description="in_stock, made_to_order, out_of_stock"),
    min_price: Decimal | None = Query(None, ge=0),
    max_price: Decimal | None = Query(None, ge=0),
    featured: bool | None = None,
    photos_updated: bool | None = Query(None, description="Only listings with new photos since first publication"),
    sort: SortParam = "newest",
    page: int = Query(1, ge=1, le=10000),
    page_size: int = Query(12, ge=1, le=60),
    db: Session = Depends(get_db),
):
    return _list(
        db, page, page_size, sort, q=q, category=category, material=material, color=color,
        occasion=occasion, availability=availability, min_price=min_price, max_price=max_price, featured=featured,
        photos_updated=photos_updated,
    )


@router.get("/search", response_model=Page[ProductCard])
def search(
    q: str = Query(..., min_length=1, max_length=100),
    sort: SortParam = "featured",
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=60),
    db: Session = Depends(get_db),
):
    return _list(db, page, page_size, sort, q=q)


@router.get("/products/facets", response_model=Facets)
def product_facets(db: Session = Depends(get_db)):
    return product_svc.facets(db)


@router.get("/products/suggest", response_model=list[SearchSuggestion])
def suggest(q: str = Query(..., min_length=2, max_length=100), db: Session = Depends(get_db)):
    stmt, order = availability.apply_sold_out_policy(db, product_svc.public_query(q=q), product_svc.SORTS["featured"])
    rows, _ = product_svc.paginate(db, stmt, 1, 6, order)
    out = []
    for p in rows:
        imgs = public_images(p)
        out.append(SearchSuggestion(
            name=p.name, slug=p.slug, price=float(p.price),
            thumb_url=public_media_path(imgs[0].thumb_key) if imgs else None,
            category=p.category.name if p.category else None,
        ))
    return out


@router.get("/products/{slug_or_id}", response_model=ProductDetail)
def get_product(slug_or_id: str, db: Session = Depends(get_db)):
    return product_detail(product_svc.get_public_product(db, slug_or_id))


@router.get("/products/{slug_or_id}/related", response_model=list[ProductCard])
def related(slug_or_id: str, limit: int = Query(8, ge=1, le=16), db: Session = Depends(get_db)):
    p = product_svc.get_public_product(db, slug_or_id)
    rows = availability.apply_policy_to_list(db, product_svc.related_products(db, p, limit))
    return [product_card(r) for r in rows]


@router.get("/categories", response_model=list[CategoryWithCount])
def categories(db: Session = Depends(get_db)):
    covers = product_svc.category_covers(db)
    out = []
    for c in catalog_svc.list_items(db, "categories", include_inactive=False):
        count, key = covers.get(c.id, (0, None))
        item = CategoryWithCount.model_validate(c)
        item.product_count = count
        item.cover_url = public_media_path(key) if key else None
        out.append(item)
    return out


@router.get("/categories/{slug}", response_model=CategoryWithCount)
def category(slug: str, db: Session = Depends(get_db)):
    for c in categories(db):
        if c.slug == slug:
            return c
    raise not_found("Collection")


@router.get("/materials", response_model=list[MaterialOut])
def materials(db: Session = Depends(get_db)):
    return catalog_svc.list_items(db, "materials", include_inactive=False)


@router.get("/colors", response_model=list[ColorOut])
def colors(db: Session = Depends(get_db)):
    return catalog_svc.list_items(db, "colors", include_inactive=False)


@router.get("/site", response_model=PublicSiteInfo)
def site_info(db: Session = Depends(get_db)):
    """Business details from the admin-edited settings (environment defaults until first edit)."""
    return site_svc.public_site_info(db)


@router.post("/enquiries", response_model=EnquiryCreated, status_code=201)
def create_enquiry(
    data: EnquiryCreate, request: Request, response: Response, db: Session = Depends(get_db),
    customer: CurrentCustomer | None = Depends(optional_customer),
):
    """Guests need no sign-in. With a valid customer token the enquiry is linked to that account."""
    if data.website:  # honeypot tripped: pretend success, store nothing
        return EnquiryCreated(id=0)
    # A retry of an already-recorded enquiry is answered without using up the rate limit.
    if enquiry_svc.find_by_idempotency_key(db, data.idempotency_key) is None:
        limiter.check(f"enquiry:{client_ip(request)}", get_settings().rate_limit_enquiries_per_hour, 3600)
    e, url, created = enquiry_svc.create_enquiry(db, data, customer_id=customer.id if customer else None)
    if not created:
        response.status_code = 200
    linked = customer is not None and e.customer_id == customer.id
    return EnquiryCreated(id=e.id, reference=e.reference, whatsapp_url=url, linked_to_account=linked)


@router.post("/newsletter", response_model=Message, status_code=201)
def newsletter(data: NewsletterIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(f"newsletter:{client_ip(request)}", 5, 3600)
    if not data.website:
        enquiry_svc.subscribe(db, str(data.email))
    return Message(message="You're subscribed")


@router.get("/media/{key}", include_in_schema=False)
def media(key: str, exp: int | None = None, sig: str | None = None, db: Session = Depends(get_db)):
    storage = get_storage()
    path = storage.path_for(key)  # validates the key format
    img = db.scalar(select(ProductImage).where(or_(ProductImage.storage_key == key, ProductImage.thumb_key == key)))
    if img is not None:
        product = db.get(Product, img.product_id)
        is_public = img.status == ImageStatus.APPROVED and product is not None and product.status == S.PUBLISHED
    else:
        # Homepage banner / Instagram images: public only while live.
        cms_public = homepage_svc.media_visibility(db, key)
        if cms_public is None:
            raise not_found("File")
        is_public = cms_public
    if not path.exists():
        raise not_found("File")
    if is_public:
        cache = "public, max-age=86400"
    elif verify_signature(key, exp, sig):
        cache = "private, max-age=600"
    else:
        raise not_found("File")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})
