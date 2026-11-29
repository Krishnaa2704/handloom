from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, model_validator

from .common import UserRef


class EnquiryItemIn(BaseModel):
    product_id: int
    variant_id: int | None = None


class EnquiryCreate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32, pattern=r"^[0-9+()\-\s]{7,32}$")
    city: str | None = Field(default=None, max_length=120)
    message: str | None = Field(default=None, max_length=2000)
    channel: Literal["form", "whatsapp"] = "form"
    items: list[EnquiryItemIn] = Field(default_factory=list, max_length=20)
    # Honeypot: real people never fill this hidden field.
    website: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def check_contact(self):
        if self.channel == "form":
            if not self.name or len(self.name.strip()) < 2:
                raise ValueError("Please tell us your name")
            if not self.email and not self.phone:
                raise ValueError("Add an email address or phone number so we can reply")
        if not self.items and not (self.message and self.message.strip()):
            raise ValueError("Choose a saree or write a message")
        return self


class EnquiryCreated(BaseModel):
    id: int
    whatsapp_url: str | None = None


class EnquiryItemOut(BaseModel):
    product_id: int | None
    product_name: str
    product_sku: str
    product_slug: str
    variant_name: str | None
    price_at_enquiry: str


class EnquiryOut(BaseModel):
    id: int
    name: str | None
    email: str | None
    phone: str | None
    city: str | None
    message: str | None
    channel: str
    status: str
    staff_notes: str | None
    handled_by: UserRef | None
    items: list[EnquiryItemOut]
    created_at: datetime
    updated_at: datetime


class EnquiryUpdate(BaseModel):
    status: Literal["new", "contacted", "closed"] | None = None
    staff_notes: str | None = Field(default=None, max_length=4000)


class NewsletterIn(BaseModel):
    email: EmailStr
    website: str | None = Field(default=None, max_length=200)


class NewsletterOut(BaseModel):
    id: int
    email: str
    is_active: bool
    created_at: datetime


class SiteInfo(BaseModel):
    whatsapp_number: str
    store_email: str
    store_phone: str
    store_address: str
