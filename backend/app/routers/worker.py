"""Worker (contributor) API: own drafts only, no publishing or approval."""
from typing import Literal

from sqlalchemy import select
from fastapi import APIRouter, Depends, File, Header, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session

from ..core.errors import not_found
from ..core.security import CurrentUser, require_worker
from ..database import get_db
from ..models import Product
from ..schemas.catalog import CategoryOut, ColorOut, MaterialOut
from ..schemas.common import Page
from ..schemas.worker import LastSaree, WorkerSubmissionItem, WorkerSummary
from ..schemas.product import (
    AssistResult,
    CommentIn,
    ImageReorder,
    ImageStaff,
    ImageUpdate,
    ProductStaff,
    ProductWrite,
)
from ..services import catalog as catalog_svc
from ..services import images as image_svc
from ..services import products as product_svc
from ..services import worker_portal as portal
from ..services import workflow
from ..services.serializers import image_staff, product_staff_list_item
from . import _staff_common as common

router = APIRouter(prefix="/worker", tags=["Worker"])
Worker = Depends(require_worker)
KEY_PATTERN = r"^[A-Za-z0-9_\-]+$"


def idempotency_key(
    key: str | None = Header(None, alias="Idempotency-Key", min_length=8, max_length=64, pattern=KEY_PATTERN),
) -> str | None:
    return key


def own_product(db: Session, product_id: int, current: CurrentUser) -> Product:
    p = db.get(Product, product_id)
    # Same 404 for "missing" and "not yours" so IDs can't be probed.
    if p is None or p.created_by_id != current.id:
        raise not_found("Submission")
    return p


@router.get("/options")
def options(db: Session = Depends(get_db), current: CurrentUser = Worker):
    return {
        "categories": [CategoryOut.model_validate(c) for c in catalog_svc.list_items(db, "categories", False)],
        "materials": [MaterialOut.model_validate(m) for m in catalog_svc.list_items(db, "materials", False)],
        "colors": [ColorOut.model_validate(c) for c in catalog_svc.list_items(db, "colors", False)],
        # The worker's own most recent choices, newest first, to list at the top.
        "recent": portal.recent_choices(db, current.id),
    }


@router.get("/summary", response_model=WorkerSummary)
def summary(db: Session = Depends(get_db), current: CurrentUser = Worker):
    return WorkerSummary(counts=portal.tab_counts(db, current.id))


@router.get("/last-saree", response_model=LastSaree | None)
def last_saree(exclude_id: int | None = None, db: Session = Depends(get_db), current: CurrentUser = Worker):
    """Details to copy from the worker's own latest saree (never photos, SKU, name or colours)."""
    return portal.last_saree(db, current.id, exclude_id)


@router.get("/submissions", response_model=Page[WorkerSubmissionItem])
def my_submissions(
    status: str | None = None,
    tab: Literal["all", "drafts", "in_review", "changes", "rejected", "approved", "archived"] | None = None,
    q: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: CurrentUser = Worker,
):
    stmt = product_svc.staff_query(status=status, q=q, category_id=None, created_by_id=current.id)
    stmt = portal.apply_tab(stmt, tab)
    activity = portal.last_activity()
    rows, total = product_svc.paginate(db, stmt, page, page_size, (activity.desc(), Product.id.desc()))
    feedback = portal.feedback_for(db, rows)
    activity_at = dict(db.execute(
        select(Product.id, activity).where(Product.id.in_([p.id for p in rows]))
    ).all()) if rows else {}
    items = []
    for p in rows:
        fb = feedback.get(p.id)
        base = product_staff_list_item(p).model_dump()
        items.append(WorkerSubmissionItem(
            **base,
            last_activity_at=activity_at.get(p.id, p.updated_at),
            feedback=fb.comment if fb else None,
            feedback_action=fb.action if fb else None,
            feedback_at=fb.created_at if fb else None,
            feedback_by=fb.author.full_name if fb and fb.author else None,
            missing=[i["message"] for i in workflow.completeness_issues(p)] if workflow.can_edit(current, p) else [],
        ))
    return Page[WorkerSubmissionItem](
        items=items, total=total, page=page, page_size=page_size, pages=product_svc.pages(total, page_size),
    )


@router.post("/submissions", response_model=ProductStaff, status_code=201)
def create_submission(
    data: ProductWrite, request: Request, response: Response, allow_duplicate: bool = False,
    key: str | None = Depends(idempotency_key),
    db: Session = Depends(get_db), current: CurrentUser = Worker,
):
    """Create a draft. With an Idempotency-Key header a retried request returns the same draft (200)."""
    if (existing := product_svc.replay_create(db, key, current)) is not None:
        response.status_code = 200
        return common.staff_view(db, existing, current)
    p = product_svc.create_product(db, data, current, request, allow_duplicate, idempotency_key=key)
    return common.staff_view(db, p, current)


@router.get("/submissions/{submission_id}", response_model=ProductStaff)
def get_submission(submission_id: int, db: Session = Depends(get_db), current: CurrentUser = Worker):
    return common.staff_view(db, own_product(db, submission_id, current), current)


@router.put("/submissions/{submission_id}", response_model=ProductStaff)
def update_submission(submission_id: int, data: ProductWrite, request: Request, db: Session = Depends(get_db), current: CurrentUser = Worker):
    p = own_product(db, submission_id, current)
    workflow.ensure_can_edit(current, p)
    return common.staff_view(db, product_svc.update_product(db, p, data, current, request), current)


@router.get("/submissions/{submission_id}/assist", response_model=AssistResult)
def assist(submission_id: int, db: Session = Depends(get_db), current: CurrentUser = Worker):
    return common.assist(own_product(db, submission_id, current))


@router.post("/submissions/{submission_id}/images", response_model=ProductStaff, status_code=201)
async def upload_images(
    submission_id: int, request: Request, files: list[UploadFile] = File(...),
    db: Session = Depends(get_db), current: CurrentUser = Worker,
):
    return await common.upload(db, own_product(db, submission_id, current), files, current, request)


@router.post("/submissions/{submission_id}/images/upload", response_model=ImageStaff, status_code=201)
async def upload_one_image(
    submission_id: int, request: Request, response: Response, file: UploadFile = File(...),
    key: str | None = Depends(idempotency_key),
    db: Session = Depends(get_db), current: CurrentUser = Worker,
):
    """Upload one photo. Send an Idempotency-Key per photo: a retry after a lost response
    returns the stored photo (200) instead of adding a copy."""
    img, created = await image_svc.upload_one(db, own_product(db, submission_id, current), file, current, request, key)
    if not created:
        response.status_code = 200
    return image_staff(img)


@router.put("/submissions/{submission_id}/images/order", response_model=ProductStaff)
def reorder(submission_id: int, data: ImageReorder, request: Request, db: Session = Depends(get_db), current: CurrentUser = Worker):
    return common.reorder(db, own_product(db, submission_id, current), data, current, request)


def _own_image(db: Session, image_id: int, current: CurrentUser):
    img = image_svc.get_image(db, image_id)
    own_product(db, img.product_id, current)
    return img


@router.patch("/images/{image_id}", response_model=ImageStaff)
def update_image(image_id: int, data: ImageUpdate, request: Request, db: Session = Depends(get_db), current: CurrentUser = Worker):
    _own_image(db, image_id, current)
    return common.update_image(db, image_id, data, current, request)


@router.delete("/images/{image_id}", status_code=204)
def delete_image(image_id: int, request: Request, db: Session = Depends(get_db), current: CurrentUser = Worker):
    image_svc.delete_image(db, _own_image(db, image_id, current), current, request)
    return Response(status_code=204)


# Declared last so it never shadows the more specific routes above.
@router.post("/submissions/{submission_id}/{action}", response_model=ProductStaff)
def submission_action(
    submission_id: int,
    action: Literal["submit", "reopen", "comment"],
    request: Request,
    body: CommentIn | None = None,
    db: Session = Depends(get_db),
    current: CurrentUser = Worker,
):
    p = own_product(db, submission_id, current)
    p = workflow.transition(db, current, p, action, body.comment if body else None, request)
    return common.staff_view(db, p, current)
