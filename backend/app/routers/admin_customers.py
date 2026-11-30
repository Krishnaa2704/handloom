"""Admin view of customer accounts. Admin role and completed MFA required."""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.security import CurrentUser, require_admin
from ..database import get_db
from ..schemas.common import Message, Page
from ..schemas.customer import AdminCustomerOut, DeletionHandledIn
from ..services import customers as svc
from ..services import products as product_svc

router = APIRouter(prefix="/admin/customers", tags=["Admin"])
Admin = Depends(require_admin)


@router.get("", response_model=Page[AdminCustomerOut])
def list_customers(
    q: str | None = Query(None, max_length=100, description="Name, email or phone"),
    pending_deletion: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    items, total = svc.admin_list(db, q, pending_deletion, page, page_size)
    return Page[AdminCustomerOut](items=items, total=total, page=page, page_size=page_size,
                                  pages=product_svc.pages(total, page_size))


@router.post("/{customer_id}/deletion-request/handled", response_model=Message)
def mark_deletion_handled(customer_id: int, request: Request, data: DeletionHandledIn | None = None,
                          db: Session = Depends(get_db), current: CurrentUser = Admin):
    svc.mark_deletion_handled(db, customer_id, data.note if data else None, current, request)
    return Message(message="Deletion request marked as handled")
