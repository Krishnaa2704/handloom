"""Customer account API: the signed-in customer's own data only."""
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from ..core.customer_auth import CurrentCustomer, require_customer
from ..database import get_db
from ..schemas.common import Page
from ..schemas.customer import (
    CustomerExport,
    CustomerProfileOut,
    CustomerProfileUpdate,
    DeletionRequestIn,
    DeletionRequestOut,
    MyEnquiryOut,
    WishlistIn,
    WishlistOut,
)
from ..services import customers as svc
from ..services import products as product_svc


def _no_store(response: Response) -> None:
    # Personal data: never kept by shared caches or the browser's back/forward cache.
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/me", tags=["Customer account"], dependencies=[Depends(_no_store)])
Customer = Depends(require_customer)


@router.get("/profile", response_model=CustomerProfileOut)
def get_profile(db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    return svc.profile_out(db, current.customer)


@router.patch("/profile", response_model=CustomerProfileOut)
def update_profile(data: CustomerProfileUpdate, request: Request, db: Session = Depends(get_db),
                   current: CurrentCustomer = Customer):
    return svc.profile_out(db, svc.update_profile(db, current.customer, data, request))


@router.get("/wishlist", response_model=WishlistOut)
def get_wishlist(db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    return svc.wishlist(db, current.id)


@router.put("/wishlist", response_model=WishlistOut)
def merge_wishlist(data: WishlistIn, db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    """Merges the browser's list into the account's list and returns the combined list."""
    return svc.merge_wishlist(db, current.customer, data.product_ids)


@router.delete("/wishlist/{product_id}", response_model=WishlistOut)
def remove_from_wishlist(product_id: int, db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    return svc.remove_from_wishlist(db, current.customer, product_id)


@router.get("/enquiries", response_model=Page[MyEnquiryOut])
def my_enquiries(page: int = Query(1, ge=1, le=10000), page_size: int = Query(10, ge=1, le=50),
                 db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    items, total = svc.my_enquiries(db, current.customer, page, page_size)
    return Page[MyEnquiryOut](items=items, total=total, page=page, page_size=page_size,
                              pages=product_svc.pages(total, page_size))


@router.get("/export", response_model=CustomerExport)
def export(response: Response, db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    response.headers["Content-Disposition"] = 'attachment; filename="handlooms-my-data.json"'
    return svc.export(db, current.customer)


@router.post("/delete-request", response_model=DeletionRequestOut, status_code=201)
def delete_request(request: Request, response: Response, data: DeletionRequestIn | None = None,
                   db: Session = Depends(get_db), current: CurrentCustomer = Customer):
    out, created = svc.request_deletion(db, current.customer, data.reason if data else None, request)
    if not created:
        response.status_code = 200
    return out
