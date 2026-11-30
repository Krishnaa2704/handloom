"""Admin: business settings and homepage CMS. Admin role + MFA on every route; all writes audited."""
from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from sqlalchemy.orm import Session

from ..core.security import CurrentUser, require_admin
from ..database import get_db
from ..schemas.site import (
    BannerAdmin,
    BannerIn,
    HomepageAdmin,
    InstagramAdmin,
    InstagramIn,
    OrderIn,
    SectionAdmin,
    SectionsUpdate,
    SiteSettingsOut,
    SiteSettingsPatch,
)
from ..services import homepage as hp
from ..services import site_settings as site_svc

router = APIRouter(prefix="/admin", tags=["Admin: website"])
Admin = Depends(require_admin)


# ---------------- settings ----------------
@router.get("/settings", response_model=SiteSettingsOut)
def get_settings_(db: Session = Depends(get_db), current: CurrentUser = Admin):
    return site_svc.settings_out(db, site_svc.get_site_settings(db))


@router.patch("/settings", response_model=SiteSettingsOut)
def patch_settings(data: SiteSettingsPatch, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return site_svc.settings_out(db, site_svc.update_site_settings(db, data, current, request))


# ---------------- homepage ----------------
@router.get("/homepage", response_model=HomepageAdmin)
def get_homepage(db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.admin_homepage(db)


@router.put("/homepage/sections", response_model=list[SectionAdmin])
def put_sections(data: SectionsUpdate, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.update_sections(db, data, current, request)


@router.post("/homepage/banners", response_model=BannerAdmin, status_code=201)
def create_banner(data: BannerIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.banner_admin(hp.create_banner(db, data, current, request))


@router.put("/homepage/banners/order", response_model=HomepageAdmin)
def order_banners(data: OrderIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    hp.reorder_banners(db, data, current, request)
    return hp.admin_homepage(db)


@router.put("/homepage/banners/{banner_id}", response_model=BannerAdmin)
def update_banner(banner_id: int, data: BannerIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.banner_admin(hp.update_banner(db, hp.get_banner(db, banner_id), data, current, request))


@router.delete("/homepage/banners/{banner_id}", status_code=204)
def delete_banner(banner_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    hp.delete_banner(db, hp.get_banner(db, banner_id), current, request)
    return Response(status_code=204)


@router.post("/homepage/banners/{banner_id}/image", response_model=BannerAdmin)
async def banner_image(banner_id: int, request: Request, file: UploadFile = File(...),
                       db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.banner_admin(await hp.set_banner_image(db, hp.get_banner(db, banner_id), [file], current, request))


@router.delete("/homepage/banners/{banner_id}/image", response_model=BannerAdmin)
def remove_banner_image(banner_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.banner_admin(hp.remove_banner_image(db, hp.get_banner(db, banner_id), current, request))


@router.post("/homepage/instagram", response_model=InstagramAdmin, status_code=201)
def create_instagram(data: InstagramIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.instagram_admin(hp.create_instagram(db, data, current, request))


@router.put("/homepage/instagram/order", response_model=HomepageAdmin)
def order_instagram(data: OrderIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    hp.reorder_instagram(db, data, current, request)
    return hp.admin_homepage(db)


@router.put("/homepage/instagram/{post_id}", response_model=InstagramAdmin)
def update_instagram(post_id: int, data: InstagramIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.instagram_admin(hp.update_instagram(db, hp.get_instagram(db, post_id), data, current, request))


@router.delete("/homepage/instagram/{post_id}", status_code=204)
def delete_instagram(post_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    hp.delete_instagram(db, hp.get_instagram(db, post_id), current, request)
    return Response(status_code=204)


@router.post("/homepage/instagram/{post_id}/image", response_model=InstagramAdmin)
async def instagram_image(post_id: int, request: Request, file: UploadFile = File(...),
                          db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.instagram_admin(await hp.set_instagram_image(db, hp.get_instagram(db, post_id), [file], current, request))


@router.delete("/homepage/instagram/{post_id}/image", response_model=InstagramAdmin)
def remove_instagram_image(post_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return hp.instagram_admin(hp.remove_instagram_image(db, hp.get_instagram(db, post_id), current, request))
