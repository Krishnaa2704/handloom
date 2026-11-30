"""Public website content: homepage configuration, fabric/occasion collections, sitemap feed."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.site import HomepagePublic, MaterialWithCount, OccasionDetail, OccasionOut, SitemapData
from ..services import collections as collections_svc
from ..services import homepage as homepage_svc

router = APIRouter(tags=["Storefront"])


@router.get("/homepage", response_model=HomepagePublic)
def homepage(db: Session = Depends(get_db)):
    """Visible sections in order, live banners and active Instagram links."""
    return homepage_svc.public_homepage(db)


@router.get("/occasions", response_model=list[OccasionOut])
def occasions(db: Session = Depends(get_db)):
    return collections_svc.occasions(db)


@router.get("/occasions/{slug}", response_model=OccasionDetail)
def occasion(slug: str, db: Session = Depends(get_db)):
    return collections_svc.occasion(db, slug)


@router.get("/materials/{slug}", response_model=MaterialWithCount)
def material(slug: str, db: Session = Depends(get_db)):
    return collections_svc.material_detail(db, slug)


@router.get("/sitemap", response_model=SitemapData)
def sitemap(db: Session = Depends(get_db)):
    """Published products and non-empty collections, for the frontend's sitemap.xml."""
    return collections_svc.sitemap_data(db)
