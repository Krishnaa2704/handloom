from pydantic import BaseModel, Field, field_validator

from .common import ORMModel


class CategoryOut(ORMModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    region: str | None = None
    sort_order: int = 0
    is_active: bool = True


class CategoryWithCount(CategoryOut):
    product_count: int = 0
    cover_url: str | None = None


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    region: str | None = Field(default=None, max_length=120)
    sort_order: int = Field(default=0, ge=0, le=10000)
    is_active: bool = True


class MaterialOut(ORMModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    is_active: bool = True


class MaterialIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = True


class ColorOut(ORMModel):
    id: int
    name: str
    slug: str
    hex: str
    is_active: bool = True


class ColorIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    hex: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    is_active: bool = True

    @field_validator("hex")
    @classmethod
    def upper_hex(cls, v: str) -> str:
        return v.upper()


class TagOut(ORMModel):
    id: int
    name: str
    slug: str


class FacetItem(BaseModel):
    slug: str
    name: str
    count: int
    hex: str | None = None


class Facets(BaseModel):
    categories: list[FacetItem]
    materials: list[FacetItem]
    colors: list[FacetItem]
    occasions: list[FacetItem]
    price_min: float
    price_max: float
