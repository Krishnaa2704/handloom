from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .common import UserRef
from .product import ImageStaff


class AIJobCreate(BaseModel):
    product_id: int
    source_image_id: int
    model_style: Literal["classic", "contemporary", "bridal", "minimal"] = "classic"
    pose: Literal["standing", "walking", "seated", "pallu_display"] = "standing"
    background: Literal["studio", "heritage_courtyard", "garden", "temple_corridor"] = "studio"
    lighting: Literal["soft_daylight", "warm_evening", "studio_even"] = "soft_daylight"
    notes: str | None = Field(default=None, max_length=500)


class AIOutputOut(BaseModel):
    id: int
    review_status: str
    rejection_reason: str | None
    reviewed_at: datetime | None
    image: ImageStaff | None
    metadata: dict


class AIJobOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    product_status: str
    source_image: ImageStaff | None
    requested_by: UserRef | None
    provider: str
    status: str
    prompt: str
    params: dict
    attempts: int
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    outputs: list[AIOutputOut]
    can_retry: bool


class AIReject(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
