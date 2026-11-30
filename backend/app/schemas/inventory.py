"""Staff-only inventory request/response models. None of these are used by public routes."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .common import UserRef

IdempotencyKey = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
OptionalIdempotencyKey = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
MAX_QTY = 100000

AdminMovementKind = Literal["receipt", "sale_retail", "sale_bulk", "return", "damage", "adjustment"]
WorkerMovementKind = Literal["receipt", "sale_retail", "damage"]
REASON_REQUIRED = {"damage", "adjustment", "return"}


def _clean(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


class _SkuModel(BaseModel):
    sku: str = Field(min_length=1, max_length=64)

    @field_validator("sku", mode="before")
    @classmethod
    def strip_sku(cls, v):
        return v.strip() if isinstance(v, str) else v


# ---------------- locations ----------------
class LocationIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{1,31}$")
    name: str = Field(min_length=2, max_length=120)
    kind: Literal["shop", "warehouse"]

    @field_validator("code")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


class LocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    kind: Literal["shop", "warehouse"] | None = None
    is_active: bool | None = None


class LocationRef(BaseModel):
    id: int
    code: str
    name: str


class LocationOut(BaseModel):
    id: int
    code: str
    name: str
    kind: str
    is_active: bool
    workers: list[UserRef]
    units_on_hand: int
    units_in_transit: int


class WorkerAssign(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=200)


class WorkerLocationOut(BaseModel):
    id: int
    code: str
    name: str
    kind: str
    is_current: bool


class CurrentLocationIn(BaseModel):
    location_id: int


# ---------------- items, balances, movements ----------------
class StockItemRef(BaseModel):
    product_id: int
    variant_id: int | None
    sku: str
    product_name: str
    variant_name: str | None
    product_status: str
    thumb_url: str | None = None


class BalanceLocation(BaseModel):
    location_id: int
    code: str
    name: str
    on_hand: int
    in_transit: int


class BalanceItem(BaseModel):
    item: StockItemRef
    total_on_hand: int
    total_in_transit: int
    locations: list[BalanceLocation]


class ItemLookup(BaseModel):
    item: StockItemRef
    locations: list[BalanceLocation]


class MovementOut(BaseModel):
    id: int
    kind: str
    quantity: int
    balance_after: int
    location: LocationRef
    item: StockItemRef
    actor: dict | None
    reason: str | None
    reference: str | None
    transfer_id: int | None
    created_at: datetime


class RecordResult(BaseModel):
    movements: list[MovementOut]
    replayed: bool


class _MovementBase(_SkuModel):
    location_id: int
    reason: str | None = Field(default=None, max_length=300)
    reference: str | None = Field(default=None, max_length=100)
    idempotency_key: str = IdempotencyKey

    @field_validator("reason", "reference", mode="before")
    @classmethod
    def strip_text(cls, v):
        return _clean(v)

    @model_validator(mode="after")
    def check(self):
        if self.kind in REASON_REQUIRED and not (self.reason and len(self.reason) >= 3):
            raise ValueError("Give a short reason for damage, returns and adjustments")
        if self.kind == "adjustment":
            if self.quantity == 0:
                raise ValueError("An adjustment can't be zero")
        elif self.quantity <= 0:
            raise ValueError("Quantity must be at least 1")
        return self


class MovementIn(_MovementBase):
    kind: AdminMovementKind
    # Units for every kind; for an adjustment, signed (+ adds, - removes).
    quantity: int = Field(ge=-MAX_QTY, le=MAX_QTY)


class WorkerMovementIn(_MovementBase):
    kind: WorkerMovementKind
    quantity: int = Field(ge=1, le=MAX_QTY)


class SaleLine(_SkuModel):
    quantity: int = Field(ge=1, le=MAX_QTY)


class BulkSaleIn(BaseModel):
    location_id: int
    reference: str = Field(min_length=1, max_length=100, description="Invoice, order or enquiry reference")
    note: str | None = Field(default=None, max_length=300)
    lines: list[SaleLine] = Field(min_length=1, max_length=200)
    idempotency_key: str = IdempotencyKey


class CountLine(_SkuModel):
    counted: int = Field(ge=0, le=MAX_QTY)
    # The balance shown in the preview. If stock moved since then, confirming is refused.
    expected_on_hand: int | None = Field(default=None, ge=0)


class CountIn(BaseModel):
    location_id: int
    lines: list[CountLine] = Field(min_length=1, max_length=500)
    note: str | None = Field(default=None, max_length=300)
    idempotency_key: str | None = OptionalIdempotencyKey


class CountPreviewLine(BaseModel):
    row: int
    sku: str
    item: StockItemRef | None
    has_record: bool
    current_on_hand: int
    counted: int
    difference: int
    error: str | None


class CountPreview(BaseModel):
    location: LocationRef
    lines: list[CountPreviewLine]
    ok: bool


class ImportRow(BaseModel):
    row: int
    sku: str
    location_code: str
    quantity: int | None
    item: StockItemRef | None
    current_on_hand: int | None
    new_on_hand: int | None
    errors: list[str]


class ImportPreview(BaseModel):
    mode: Literal["count", "receipt"]
    rows: list[ImportRow]
    total_rows: int
    error_rows: int
    ok: bool
    preview_token: str


class ImportResult(BaseModel):
    applied_rows: int
    replayed: bool


# ---------------- transfers ----------------
class TransferItemIn(_SkuModel):
    quantity: int = Field(ge=1, le=MAX_QTY)


class TransferIn(BaseModel):
    from_location_id: int
    to_location_id: int
    note: str | None = Field(default=None, max_length=500)
    items: list[TransferItemIn] = Field(min_length=1, max_length=200)
    idempotency_key: str | None = OptionalIdempotencyKey

    @model_validator(mode="after")
    def different(self):
        if self.from_location_id == self.to_location_id:
            raise ValueError("Choose two different locations")
        return self


class TransferUpdate(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    items: list[TransferItemIn] = Field(min_length=1, max_length=200)


class TransferItemOut(BaseModel):
    id: int
    item: StockItemRef
    quantity: int


class TransferOut(BaseModel):
    id: int
    reference: str
    status: str
    from_location: LocationRef
    to_location: LocationRef
    note: str | None
    items: list[TransferItemOut]
    total_units: int
    created_by: UserRef | None
    created_at: datetime
    dispatched_by: UserRef | None
    dispatched_at: datetime | None
    received_by: UserRef | None
    received_at: datetime | None
    cancelled_by: UserRef | None
    cancelled_at: datetime | None
