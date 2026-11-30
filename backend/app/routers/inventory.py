"""Inventory API.

/admin/inventory/...  admin only (with MFA): everything.
/worker/inventory/... workers: receipts, retail sales and damage at their assigned locations.
Nothing here is public; customers only ever see the derived availability state.
"""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.security import CurrentUser, require_admin, require_worker
from ..database import get_db
from ..models import StockTransfer
from ..schemas.common import Message, Page
from ..schemas.inventory import (
    BalanceItem,
    BulkSaleIn,
    CountIn,
    CountPreview,
    CountPreviewLine,
    CurrentLocationIn,
    ImportPreview,
    ImportResult,
    ItemLookup,
    LocationIn,
    LocationOut,
    LocationUpdate,
    MovementIn,
    MovementOut,
    RecordResult,
    TransferIn,
    TransferOut,
    TransferUpdate,
    WorkerAssign,
    WorkerLocationOut,
    WorkerMovementIn,
)
from ..services import inventory as inv
from ..services import stock_import
from ..services import transfers as tr
from ..services.products import pages

admin_router = APIRouter(prefix="/admin/inventory", tags=["Inventory (admin)"])
worker_router = APIRouter(prefix="/worker/inventory", tags=["Inventory (worker)"])
Admin = Depends(require_admin)
Worker = Depends(require_worker)


def _result(db: Session, response: Response, movements, replayed: bool) -> RecordResult:
    if replayed:
        response.status_code = 200
    return RecordResult(movements=inv.movement_outs(db, movements), replayed=replayed)


def _location_out(db: Session, location_id: int) -> LocationOut:
    return next(l for l in inv.locations_out(db) if l.id == location_id)


# ---------------- admin: locations ----------------
@admin_router.get("/locations", response_model=list[LocationOut])
def locations(db: Session = Depends(get_db), current: CurrentUser = Admin):
    return inv.locations_out(db)


@admin_router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(data: LocationIn, request: Request, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return _location_out(db, inv.create_location(db, data, current, request).id)


@admin_router.patch("/locations/{location_id}", response_model=LocationOut)
def update_location(location_id: int, data: LocationUpdate, request: Request, db: Session = Depends(get_db),
                    current: CurrentUser = Admin):
    return _location_out(db, inv.update_location(db, location_id, data, current, request).id)


@admin_router.put("/locations/{location_id}/workers", response_model=LocationOut)
def assign_workers(location_id: int, data: WorkerAssign, request: Request, db: Session = Depends(get_db),
                   current: CurrentUser = Admin):
    inv.assign_workers(db, location_id, data.user_ids, current, request)
    return _location_out(db, location_id)


# ---------------- admin: stock and movements ----------------
@admin_router.get("/balances", response_model=Page[BalanceItem])
def balances(
    location_id: int | None = None,
    q: str | None = Query(None, max_length=100),
    low_stock: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    items, total = inv.balances_page(db, location_id=location_id, q=q, low_stock=low_stock, page=page, page_size=page_size)
    return Page[BalanceItem](items=items, total=total, page=page, page_size=page_size, pages=pages(total, page_size))


@admin_router.get("/items", response_model=list[ItemLookup])
def search_items(q: str = Query(..., min_length=1, max_length=100), db: Session = Depends(get_db),
                 current: CurrentUser = Admin):
    return [ItemLookup(item=i, locations=l) for i, l in inv.search_items(db, q)]


def _date_range(date_from: date | None, date_to: date | None):
    return date_from, (date_to + timedelta(days=1)) if date_to else None


@admin_router.get("/movements", response_model=Page[MovementOut])
def movements(
    location_id: int | None = None,
    kind: str | None = Query(None, max_length=200, description="Comma-separated kinds"),
    q: str | None = Query(None, max_length=100, description="SKU, saree name or reference"),
    actor_id: int | None = None,
    product_id: int | None = None,
    transfer_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    start, end = _date_range(date_from, date_to)
    stmt = inv.movements_query(location_id=location_id, kind=kind, q=q, actor_id=actor_id, product_id=product_id,
                               transfer_id=transfer_id, date_from=start, date_to=end)
    items, total = inv.page_movements(db, stmt, page, page_size)
    return Page[MovementOut](items=items, total=total, page=page, page_size=page_size, pages=pages(total, page_size))


@admin_router.post("/movements", response_model=RecordResult, status_code=201)
def record_movement(data: MovementIn, request: Request, response: Response, db: Session = Depends(get_db),
                    current: CurrentUser = Admin):
    return _result(db, response, *inv.record_movement(db, data, current, request, as_worker=False))


@admin_router.post("/bulk-sale", response_model=RecordResult, status_code=201)
def bulk_sale(data: BulkSaleIn, request: Request, response: Response, db: Session = Depends(get_db),
              current: CurrentUser = Admin):
    return _result(db, response, *inv.bulk_sale(db, data, current, request))


# ---------------- admin: counts and CSV import ----------------
@admin_router.post("/counts/preview", response_model=CountPreview)
def count_preview(data: CountIn, db: Session = Depends(get_db), current: CurrentUser = Admin):
    loc, lines = inv.count_preview(db, data)
    return CountPreview(location=inv.location_ref(loc), lines=[CountPreviewLine(**ln) for ln in lines],
                        ok=all(ln["error"] is None for ln in lines))


@admin_router.post("/counts/confirm", response_model=RecordResult, status_code=201)
def count_confirm(data: CountIn, request: Request, response: Response, db: Session = Depends(get_db),
                  current: CurrentUser = Admin):
    return _result(db, response, *inv.count_confirm(db, data, current, request))


@admin_router.post("/import/preview", response_model=ImportPreview)
async def import_preview(file: UploadFile = File(...), mode: Literal["count", "receipt"] = Form("count"),
                         db: Session = Depends(get_db), current: CurrentUser = Admin):
    raw = await file.read(stock_import.MAX_BYTES + 1)
    return stock_import.preview(db, raw, mode)


@admin_router.post("/import/confirm", response_model=ImportResult, status_code=201)
async def import_confirm(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    mode: Literal["count", "receipt"] = Form("count"),
    preview_token: str = Form(..., min_length=8, max_length=64),
    idempotency_key: str = Form(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    raw = await file.read(stock_import.MAX_BYTES + 1)
    applied, replayed = stock_import.confirm(db, raw, mode, preview_token, idempotency_key, current, request)
    if replayed:
        response.status_code = 200
    return ImportResult(applied_rows=applied, replayed=replayed)


# ---------------- admin: transfers ----------------
@admin_router.get("/transfers", response_model=Page[TransferOut])
def transfers(
    status: Literal["draft", "dispatched", "received", "cancelled"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: CurrentUser = Admin,
):
    stmt = select(StockTransfer)
    if status:
        stmt = stmt.where(StockTransfer.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(StockTransfer.created_at.desc(), StockTransfer.id.desc())
                      .limit(page_size).offset((page - 1) * page_size)).unique().all()
    return Page[TransferOut](items=[tr.transfer_out(db, t) for t in rows], total=total, page=page,
                             page_size=page_size, pages=pages(total, page_size))


@admin_router.post("/transfers", response_model=TransferOut, status_code=201)
def create_transfer(data: TransferIn, request: Request, response: Response, db: Session = Depends(get_db),
                    current: CurrentUser = Admin):
    t, replayed = tr.create_transfer(db, data, current, request)
    if replayed:
        response.status_code = 200
    return tr.transfer_out(db, t)


@admin_router.get("/transfers/{transfer_id}", response_model=TransferOut)
def get_transfer(transfer_id: int, db: Session = Depends(get_db), current: CurrentUser = Admin):
    return tr.transfer_out(db, tr.get_transfer(db, transfer_id))


@admin_router.put("/transfers/{transfer_id}", response_model=TransferOut)
def update_transfer(transfer_id: int, data: TransferUpdate, request: Request, db: Session = Depends(get_db),
                    current: CurrentUser = Admin):
    return tr.transfer_out(db, tr.update_transfer(db, transfer_id, data, current, request))


@admin_router.post("/transfers/{transfer_id}/{action}", response_model=TransferOut)
def transfer_action(transfer_id: int, action: Literal["dispatch", "receive", "cancel"], request: Request,
                    db: Session = Depends(get_db), current: CurrentUser = Admin):
    fn = {"dispatch": tr.dispatch, "receive": tr.receive, "cancel": tr.cancel}[action]
    return tr.transfer_out(db, fn(db, transfer_id, current, request))


# ---------------- worker ----------------
@worker_router.get("/locations", response_model=list[WorkerLocationOut])
def my_locations(db: Session = Depends(get_db), current: CurrentUser = Worker):
    return [WorkerLocationOut(id=l.id, code=l.code, name=l.name, kind=l.kind, is_current=c)
            for l, c in inv.my_locations(db, current.id)]


@worker_router.put("/current-location", response_model=Message)
def set_current_location(data: CurrentLocationIn, request: Request, db: Session = Depends(get_db),
                         current: CurrentUser = Worker):
    inv.set_current_location(db, current, data.location_id, request)
    return Message(message="Location saved")


@worker_router.get("/items", response_model=list[ItemLookup])
def worker_items(q: str = Query(..., min_length=1, max_length=100), db: Session = Depends(get_db),
                 current: CurrentUser = Worker):
    """Find a saree by SKU or name; shows stock only at the worker's own locations."""
    mine = inv.worker_location_ids(db, current.id)
    return [ItemLookup(item=i, locations=l) for i, l in inv.search_items(db, q, location_ids=mine, limit=10)]


@worker_router.post("/movements", response_model=RecordResult, status_code=201)
def worker_record(data: WorkerMovementIn, request: Request, response: Response, db: Session = Depends(get_db),
                  current: CurrentUser = Worker):
    return _result(db, response, *inv.record_movement(db, data, current, request, as_worker=True))


@worker_router.get("/movements", response_model=Page[MovementOut])
def worker_movements(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                     db: Session = Depends(get_db), current: CurrentUser = Worker):
    items, total = inv.page_movements(db, inv.movements_query(actor_id=current.id), page, page_size)
    return Page[MovementOut](items=items, total=total, page=page, page_size=page_size, pages=pages(total, page_size))
