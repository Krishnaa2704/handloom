"""Admin API. Every route requires the admin role and a completed MFA sign-in."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..ai import jobs as ai_jobs
from ..core.enums import AIJobStatus, EnquiryStatus, ImageStatus, ProductStatus as S
from ..core.errors import AppError, not_found
from ..core.security import CurrentUser, require_admin
from ..database import get_db
from ..models import (
    AIGenerationJob,
    AIGenerationOutput,
    AuditLog,
    Enquiry,
    NewsletterSubscriber,
    Product,
    User,
)
from ..schemas.ai import AIJobCreate, AIJobOut, AIOutputOut, AIReject
from ..schemas.catalog import CategoryIn, CategoryOut, ColorIn, ColorOut, MaterialIn, MaterialOut
from ..schemas.common import Message, Page
from ..schemas.engagement import EnquiryOut, EnquiryStatusName, EnquiryUpdate, NewsletterOut
from ..schemas.product import (
    AssistResult,
    ImageReorder,
    ImageStaff,
    ImageUpdate,
    ProductStaff,
    ProductStaffListItem,
    ProductWrite,
    ReviewDecision,
)
from ..schemas.user import AuditOut, DashboardOut, StaffCreate, StaffOut, StaffUpdate
from ..services import catalog as catalog_svc
from ..services import enquiries as enquiry_svc
from ..services import images as image_svc
from ..services import products as product_svc
from ..services import users as user_svc
from ..services import workflow
from ..services.serializers import enquiry_out, product_staff_list_item
from . import _staff_common as common

router = APIRouter(prefix="/admin", tags=["Admin"])
Admin = Depends(require_admin)


def audit_out(a: AuditLog) -> AuditOut:
    return AuditOut(
        id=a.id, action=a.action, entity_type=a.entity_type, entity_id=a.entity_id, details=a.details,
        ip_address=a.ip_address, created_at=a.created_at,
        actor={"id": a.actor.id, "full_name": a.actor.full_name} if a.actor else None,
    )


# ---------------- dashboard ----------------
@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db), current: CurrentUser = Admin):
    by_status = dict(db.execute(select(Product.status, func.count(Product.id)).group_by(Product.status)).all())
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    published = db.scalars(select(Product).where(Product.status == S.PUBLISHED.value)).unique().all()
    incomplete = sum(1 for p in published if workflow.completeness_issues(p, for_publish=True))
    recent = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(12)).all()
    return DashboardOut(
        products_by_status={s.value: by_status.get(s.value, 0) for s in S},
        awaiting_review=by_status.get(S.SUBMITTED.value, 0) + by_status.get(S.UNDER_REVIEW.value, 0),
        ai_pending_review=db.scalar(select(func.count(AIGenerationOutput.id)).where(AIGenerationOutput.review_status == ImageStatus.PENDING.value)) or 0,
        ai_failed=db.scalar(select(func.count(AIGenerationJob.id)).where(AIGenerationJob.status == AIJobStatus.FAILED.value)) or 0,
        new_enquiries=db.scalar(select(func.count(Enquiry.id)).where(Enquiry.status.in_([EnquiryStatus.NEW.value, EnquiryStatus.INITIATED.value]))) or 0,
        enquiries_last_7_days=db.scalar(select(func.count(Enquiry.id)).where(Enquiry.created_at >= week_ago)) or 0,
        subscribers=db.scalar(select(func.count(NewsletterSubscriber.id)).where(NewsletterSubscriber.is_active.is_(True))) or 0,
        incomplete_published=incomplete,
        recent_activity=[audit_out(a) for a in recent],
    )


# ---------------- products ----------------
@router.get("/products", response_model=Page[ProductStaffListItem])
def admin_products(
    status: str | None = Query(None, description="A status, 'active' or 'awaiting_review'"),
    q: str | None = Query(None, max_length=100),
    category_id: int | None = None,
    sort: Literal["updated", "submitted", "name", "price"] = "updated",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    order = {
        "updated": (Product.updated_at.desc(),),
        "submitted": (Product.submitted_at.asc().nulls_last(), Product.id),
        "name": (Product.name.asc(),),
        "price": (Product.price.desc(),),
    }[sort]
    stmt = product_svc.staff_query(status=status, q=q, category_id=category_id, created_by_id=None)
    rows, total = product_svc.paginate(db, stmt, page, page_size, order)
    return Page[ProductStaffListItem](
        items=[product_staff_list_item(p) for p in rows], total=total, page=page, page_size=page_size,
        pages=product_svc.pages(total, page_size),
    )


@router.post("/products", response_model=ProductStaff, status_code=201)
def create_product(
    data: ProductWrite, request: Request, allow_duplicate: bool = False,
    db: Session = Depends(get_db), current: CurrentUser = Admin,
):
    p = product_svc.create_product(db, data, current, request, allow_duplicate)
    return common.staff_view(db, p, current)


@router.get("/products/{product_id}", response_model=ProductStaff)
def get_product(product_id: int, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return common.staff_view(db, product_svc.get_product(db, product_id), current)


@router.put("/products/{product_id}", response_model=ProductStaff)
def update_product(product_id: int, data: ProductWrite, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    p = product_svc.get_product(db, product_id)
    workflow.ensure_can_edit(current, p)
    return common.staff_view(db, product_svc.update_product(db, p, data, current, request), current)


@router.delete("/products/{product_id}", response_model=Message)
def archive_or_delete_product(
    product_id: int, request: Request, permanent: bool = False,
    db: Session = Depends(get_db), current: CurrentUser = Admin,
):
    """Archives by default. `permanent=true` deletes an already-archived product and its files."""
    p = product_svc.get_product(db, product_id)
    if not permanent:
        workflow.transition(db, current, p, "archive", None, request)
        return Message(message="Product archived")
    if p.status != S.ARCHIVED:
        raise AppError(409, "archive_first", "Archive the product before deleting it permanently")
    from ..services.inventory import has_stock_history

    if has_stock_history(db, p.id):
        raise AppError(409, "has_stock_history", "This saree has stock records, so it stays archived instead of being deleted")
    keys = [k for i in p.images for k in i.stored_keys]
    from ..core import audit
    from ..core.storage import get_storage

    audit.record(db, actor_id=current.id, action="product.delete", entity_type="product", entity_id=p.id,
                 details={"sku": p.sku, "name": p.name}, request=request)
    db.delete(p)
    db.commit()
    get_storage().delete(*keys)
    return Message(message="Product deleted permanently")


@router.get("/products/{product_id}/assist", response_model=AssistResult)
def assist(product_id: int, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return common.assist(product_svc.get_product(db, product_id))


@router.post("/products/{product_id}/images", response_model=ProductStaff, status_code=201)
async def upload_images(
    product_id: int, request: Request, files: list[UploadFile] = File(...),
    db: Session = Depends(get_db), current: CurrentUser = Admin,
):
    return await common.upload(db, product_svc.get_product(db, product_id), files, current, request)


@router.put("/products/{product_id}/images/order", response_model=ProductStaff)
def reorder_images(product_id: int, data: ImageReorder, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return common.reorder(db, product_svc.get_product(db, product_id), data, current, request)


@router.patch("/images/{image_id}", response_model=ImageStaff)
def update_image(image_id: int, data: ImageUpdate, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return common.update_image(db, image_id, data, current, request)


@router.delete("/images/{image_id}", status_code=204)
def delete_image(image_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    image_svc.delete_image(db, image_svc.get_image(db, image_id), current, request)
    return Response(status_code=204)


# ---------------- AI ----------------
@router.post("/ai/generate", response_model=AIJobOut, status_code=202)
def ai_generate(data: AIJobCreate, request: Request, background: BackgroundTasks,
                db: Session = Depends(get_db), current: CurrentUser = Admin):
    job = ai_jobs.create_job(db, data, current, request)
    background.add_task(ai_jobs.process_job, job.id)
    return ai_jobs.job_out(job)


@router.get("/ai/jobs", response_model=Page[AIJobOut])
def ai_jobs_list(
    status: str | None = None,
    review: Literal["pending"] | None = None,
    product_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    stmt = select(AIGenerationJob)
    if status:
        stmt = stmt.where(AIGenerationJob.status == status)
    if product_id:
        stmt = stmt.where(AIGenerationJob.product_id == product_id)
    if review == "pending":
        stmt = stmt.where(AIGenerationJob.id.in_(
            select(AIGenerationOutput.job_id).where(AIGenerationOutput.review_status == ImageStatus.PENDING.value)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AIGenerationJob.created_at.desc()).limit(page_size).offset((page - 1) * page_size)).unique().all()
    return Page[AIJobOut](items=[ai_jobs.job_out(j) for j in rows], total=total, page=page, page_size=page_size,
                          pages=product_svc.pages(total, page_size))


@router.get("/ai/jobs/{job_id}", response_model=AIJobOut)
def ai_job(job_id: int, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return ai_jobs.job_out(ai_jobs.get_job(db, job_id))


@router.post("/ai/jobs/{job_id}/retry", response_model=AIJobOut)
def ai_retry(job_id: int, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), current: CurrentUser = Admin):
    job = ai_jobs.retry_job(db, ai_jobs.get_job(db, job_id), current, request)
    background.add_task(ai_jobs.process_job, job.id)
    return ai_jobs.job_out(job)


@router.post("/ai/jobs/{job_id}/cancel", response_model=AIJobOut)
def ai_cancel(job_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return ai_jobs.job_out(ai_jobs.cancel_job(db, ai_jobs.get_job(db, job_id), current, request))


def _output_for_job(db: Session, job_id: int) -> int:
    job = ai_jobs.get_job(db, job_id)
    pending = [o for o in job.outputs if o.review_status == ImageStatus.PENDING]
    if not pending:
        raise AppError(409, "nothing_to_review", "This job has no preview waiting for review")
    return pending[0].id


def _output_out(o: AIGenerationOutput) -> AIOutputOut:
    from ..services.serializers import image_staff

    return AIOutputOut(id=o.id, review_status=o.review_status, rejection_reason=o.rejection_reason,
                       reviewed_at=o.reviewed_at, image=image_staff(o.image) if o.image else None, metadata=o.metadata_json)


@router.post("/ai/jobs/{job_id}/approve", response_model=AIOutputOut)
def ai_approve(job_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return _output_out(ai_jobs.review_output(db, _output_for_job(db, job_id), True, None, current, request))


@router.post("/ai/jobs/{job_id}/reject", response_model=AIOutputOut)
def ai_reject(job_id: int, data: AIReject, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return _output_out(ai_jobs.review_output(db, _output_for_job(db, job_id), False, data.reason, current, request))


# ---------------- catalog ----------------
def _catalog_routes(kind: str, In, Out):
    @router.get(f"/{kind}", response_model=list[Out], name=f"list_{kind}")
    def _list(db: Session = Depends(get_db), current: CurrentUser = Admin):
        return catalog_svc.list_items(db, kind, include_inactive=True)

    @router.post(f"/{kind}", response_model=Out, status_code=201, name=f"create_{kind}")
    def _create(data: In, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
        return catalog_svc.create_item(db, kind, data, current, request)

    @router.put(f"/{kind}/{{item_id}}", response_model=Out, name=f"update_{kind}")
    def _update(item_id: int, data: In, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
        return catalog_svc.update_item(db, kind, item_id, data, current, request)

    @router.delete(f"/{kind}/{{item_id}}", status_code=204, name=f"delete_{kind}")
    def _delete(item_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
        catalog_svc.delete_item(db, kind, item_id, current, request)
        return Response(status_code=204)


_catalog_routes("categories", CategoryIn, CategoryOut)
_catalog_routes("materials", MaterialIn, MaterialOut)
_catalog_routes("colors", ColorIn, ColorOut)


# ---------------- users ----------------
@router.get("/users", response_model=list[StaffOut])
def users(db: Session = Depends(get_db), current: CurrentUser = Admin):
    return [user_svc.staff_out(u) for u in db.scalars(select(User).order_by(User.full_name))]


@router.post("/users", response_model=StaffOut, status_code=201)
def create_user(data: StaffCreate, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return user_svc.staff_out(user_svc.create_staff(db, data, current, request))


@router.patch("/users/{user_id}", response_model=StaffOut)
def update_user(user_id: int, data: StaffUpdate, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return user_svc.staff_out(user_svc.update_staff(db, user_id, data, current, request))


@router.post("/users/{user_id}/reset-mfa", status_code=204)
def reset_user_mfa(user_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    """Remove another staff member's two-step login (lost authenticator). They enrol again at next sign-in."""
    user_svc.reset_staff_mfa(db, user_id, current, request)
    return Response(status_code=204)


@router.get("/roles", response_model=list[dict])
def roles(db: Session = Depends(get_db), current: CurrentUser = Admin):
    return [{"name": r.name, "description": r.description} for r in user_svc.ensure_roles(db).values()]


# ---------------- enquiries & newsletter ----------------
@router.get("/enquiries", response_model=Page[EnquiryOut])
def enquiries(
    status: EnquiryStatusName | None = None,
    channel: Literal["form", "whatsapp"] | None = None,
    enquiry_type: Literal["retail", "wholesale"] | None = None,
    q: str | None = Query(None, max_length=100, description="Reference, name, phone or email"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    stmt = select(Enquiry)
    if status:
        stmt = stmt.where(Enquiry.status == status)
    if channel:
        stmt = stmt.where(Enquiry.channel == channel)
    if enquiry_type:
        stmt = stmt.where(Enquiry.enquiry_type == enquiry_type)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Enquiry.reference.ilike(like), Enquiry.name.ilike(like),
                              Enquiry.phone.ilike(like), Enquiry.email.ilike(like), Enquiry.business_name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Enquiry.created_at.desc()).limit(page_size).offset((page - 1) * page_size)).unique().all()
    return Page[EnquiryOut](items=[enquiry_out(e) for e in rows], total=total, page=page, page_size=page_size,
                            pages=product_svc.pages(total, page_size))


@router.patch("/enquiries/{enquiry_id}", response_model=EnquiryOut)
def update_enquiry(enquiry_id: int, data: EnquiryUpdate, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return enquiry_out(enquiry_svc.update_enquiry(db, enquiry_id, data, current, request))


@router.get("/newsletter", response_model=list[NewsletterOut])
def subscribers(db: Session = Depends(get_db), current: CurrentUser = Admin):
    return [NewsletterOut(id=s.id, email=s.email, is_active=s.is_active, created_at=s.created_at)
            for s in db.scalars(select(NewsletterSubscriber).order_by(NewsletterSubscriber.created_at.desc()))]


# ---------------- audit ----------------
@router.get("/audit-logs", response_model=Page[AuditOut])
def audit_logs(
    entity_type: str | None = None,
    entity_id: str | None = None,
    action: str | None = Query(None, max_length=80),
    actor_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    stmt = select(AuditLog)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"{action}%"))
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(page_size).offset((page - 1) * page_size)).unique().all()
    return Page[AuditOut](items=[audit_out(a) for a in rows], total=total, page=page, page_size=page_size,
                          pages=product_svc.pages(total, page_size))


# Declared last so it never shadows the more specific routes above.
@router.post("/products/{product_id}/{action}", response_model=ProductStaff)
def product_action(
    product_id: int,
    action: Literal["start_review", "approve", "reject", "request_changes", "publish", "unpublish", "archive", "restore", "comment"],
    request: Request,
    body: ReviewDecision | None = None,
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    p = product_svc.get_product(db, product_id)
    p = workflow.transition(db, current, p, action, body.comment if body else None, request)
    return common.staff_view(db, p, current)
