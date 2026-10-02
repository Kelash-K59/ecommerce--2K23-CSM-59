import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKU_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,63}$")

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Slug = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Id = Annotated[int, Field(strict=True, gt=0)]
# Strict ints: 19.99, "100" and true are rejected. Money = integer minor units.
PriceMinor = Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]
Stock = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]
OptionValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Description = Annotated[str, StringConstraints(max_length=10000)]


def check_slug(v: str | None) -> str | None:
    if v is not None and not SLUG_RE.match(v):
        raise ValueError("Use lowercase letters, digits and hyphens only")
    return v


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(Strict):
    email: str
    password: str


class CategoryCreate(Strict):
    name: Name
    slug: Slug
    parent_id: Id | None = None

    @field_validator("slug")
    @classmethod
    def slug_ok(cls, v):
        return check_slug(v)


class CategoryPatch(Strict):
    name: Name | None = None
    slug: Slug | None = None
    parent_id: Id | None = None  # explicit null = move to root
    is_active: bool | None = None

    @field_validator("slug")
    @classmethod
    def slug_ok(cls, v):
        return check_slug(v)


class ProductCreate(Strict):  # status is not accepted: new products are always drafts
    name: Name
    slug: Slug
    description: Description = ""
    category_id: Id

    @field_validator("slug")
    @classmethod
    def slug_ok(cls, v):
        return check_slug(v)


class ProductPatch(Strict):
    name: Name | None = None
    slug: Slug | None = None
    description: Description | None = None
    status: Literal["draft", "active", "archived"] | None = None
    category_id: Id | None = None

    @field_validator("slug")
    @classmethod
    def slug_ok(cls, v):
        return check_slug(v)


class SkuCreate(Strict):
    sku_code: str
    price_minor: PriceMinor
    stock_quantity: Stock
    is_active: bool = True
    variant_id: Id | None = None
    options: dict[str, OptionValue] | None = None

    @field_validator("sku_code")
    @classmethod
    def code_ok(cls, v: str) -> str:
        v = v.strip().upper()
        if not SKU_RE.match(v):
            raise ValueError('SKU code: 2-64 chars, letters, digits, "-" or "_"')
        return v

    @field_validator("options")
    @classmethod
    def keys_ok(cls, v):
        if v is not None and any(not (1 <= len(k.strip()) <= 40) for k in v):
            raise ValueError("Option names must be 1-40 characters")
        return v

    @model_validator(mode="after")
    def not_both(self):
        if self.variant_id is not None and self.options is not None:
            raise ValueError("Send either variant_id or options, not both")
        return self


class SkuPatch(Strict):
    price_minor: PriceMinor | None = None
    stock_quantity: Stock | None = None
    is_active: bool | None = None


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CategoryOut(Out):
    id: int
    parent_id: int | None
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SkuOut(Out):
    id: int
    variant_id: int
    sku_code: str
    price_minor: int
    currency: str
    stock_quantity: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VariantOut(Out):
    id: int
    option_values: dict
    skus: list[SkuOut]


class ProductOut(Out):
    id: int
    category_id: int
    name: str
    slug: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime
    variants: list[VariantOut]
