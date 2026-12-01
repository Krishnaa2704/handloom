from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

RoleLiteral = Literal["admin", "worker"]


def _password_rules(v: str) -> str:
    if len(v) < 10 or not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
        raise ValueError("Password needs at least 10 characters, including letters and numbers")
    return v


class MeOut(BaseModel):
    id: int
    email: str
    full_name: str
    roles: list[str]
    is_admin: bool
    is_worker: bool
    mfa_passed: bool
    mfa_required: bool
    mfa_enrolled: bool
    email_verified: bool


class StaffOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone: str | None
    roles: list[str]
    is_active: bool
    has_login: bool
    last_login_at: datetime | None
    created_at: datetime


class StaffCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(max_length=128)
    roles: list[RoleLiteral] = Field(min_length=1)

    @field_validator("password")
    @classmethod
    def pw(cls, v: str) -> str:
        return _password_rules(v)


class StaffUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    roles: list[RoleLiteral] | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=128)

    @field_validator("password")
    @classmethod
    def pw(cls, v):
        return None if v is None else _password_rules(v)


class AuditOut(BaseModel):
    id: int
    action: str
    entity_type: str
    entity_id: str | None
    details: dict
    ip_address: str | None
    actor: dict | None
    created_at: datetime


class DashboardOut(BaseModel):
    products_by_status: dict[str, int]
    awaiting_review: int
    ai_pending_review: int
    ai_failed: int
    new_enquiries: int
    enquiries_last_7_days: int
    subscribers: int
    incomplete_published: int
    recent_activity: list[AuditOut]
