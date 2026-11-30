"""Worker portal responses."""
from datetime import datetime

from pydantic import BaseModel

from .product import ProductStaffListItem


class WorkerSubmissionItem(ProductStaffListItem):
    last_activity_at: datetime
    # Latest reviewer note when the item needs the worker's action (changes requested or rejected).
    feedback: str | None = None
    feedback_action: str | None = None
    feedback_at: datetime | None = None
    feedback_by: str | None = None
    # What still blocks submitting (only for items the worker can edit).
    missing: list[str] = []


class WorkerSummary(BaseModel):
    counts: dict[str, int]


class LastSareeSource(BaseModel):
    id: int
    name: str
    sku: str
    category: str | None


class LastSaree(BaseModel):
    source: LastSareeSource
    fields: dict
