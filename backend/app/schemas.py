"""Pydantic request/response schemas - this is where input validation lives."""
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .models import CommissionStatus, OrderStatus, PaymentStatus, Role, SettlementStatus, VendorStatus


def _as_utc(d: datetime) -> datetime:
    # SQLite drops tzinfo; values are always stored in UTC, so re-attach it before
    # serialising (otherwise browsers would parse them as local time).
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d


UTCDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["customer", "vendor"] = "customer"
    # vendor-only fields
    store_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9]{10,13}$")
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def vendor_needs_store(self):
        if self.role == "vendor" and not self.store_name:
            raise ValueError("store_name is required for vendor registration")
        return self


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class VendorBrief(ORM):
    id: int
    store_name: str
    slug: str
    status: VendorStatus


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: Role
    created_at: UTCDatetime
    vendor: VendorBrief | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --------------------------------------------------------------------------- catalog
class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    parent_id: int | None = None


class CategoryOut(ORM):
    id: int
    name: str
    slug: str
    parent_id: int | None


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category_id: int | None = None
    image_url: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=40)
    price: float = Field(gt=0, le=1_000_000)
    mrp: float | None = Field(default=None, gt=0, le=1_000_000)
    stock: int = Field(default=0, ge=0, le=1_000_000)
    is_active: bool = True

    @model_validator(mode="after")
    def mrp_gte_price(self):
        if self.mrp is not None and self.mrp < self.price:
            raise ValueError("mrp must be greater than or equal to price")
        return self


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category_id: int | None = None
    image_url: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=40)
    price: float | None = Field(default=None, gt=0, le=1_000_000)
    mrp: float | None = Field(default=None, gt=0, le=1_000_000)
    stock: int | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool | None = None


class InventoryIn(BaseModel):
    quantity: int = Field(ge=0, le=1_000_000)
    low_stock_threshold: int | None = Field(default=None, ge=0)


class ProductOut(ORM):
    id: int
    name: str
    description: str | None
    image_url: str | None
    unit: str | None
    price: float
    mrp: float | None
    discount_pct: float | None = None
    is_active: bool
    stock: int = 0
    category: CategoryOut | None
    vendor: VendorBrief
    created_at: UTCDatetime
    updated_at: UTCDatetime


class Page(BaseModel):
    total: int
    page: int
    page_size: int


class ProductPage(Page):
    items: list[ProductOut]


# --------------------------------------------------------------------------- orders
class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=100)


class CheckoutIn(BaseModel):
    items: list[CartItemIn] = Field(min_length=1, max_length=100)
    shipping_name: str = Field(min_length=2, max_length=120)
    shipping_phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")
    shipping_address: str = Field(min_length=10, max_length=500)
    payment_method: Literal["cod", "upi", "card"] = "cod"

    @field_validator("items")
    @classmethod
    def unique_products(cls, items: list[CartItemIn]):
        if len({i.product_id for i in items}) != len(items):
            raise ValueError("duplicate product_id in cart; merge quantities instead")
        return items


class OrderItemOut(ORM):
    id: int
    product_id: int | None
    product_name: str
    unit_price: float
    quantity: int
    line_total: float


class VendorOrderOut(ORM):
    id: int
    order_id: int
    vendor: VendorBrief
    status: OrderStatus
    subtotal: float
    commission_rate: float
    commission_amount: float
    vendor_payout: float
    items: list[OrderItemOut]
    created_at: UTCDatetime
    updated_at: UTCDatetime


class PaymentOut(ORM):
    id: int
    amount: float
    method: str
    provider: str
    provider_ref: str | None
    status: PaymentStatus
    refunded_amount: float


class OrderOut(ORM):
    id: int
    status: OrderStatus
    subtotal: float
    delivery_fee: float
    total: float
    shipping_name: str
    shipping_phone: str
    shipping_address: str
    payment_method: str
    created_at: UTCDatetime
    vendor_orders: list[VendorOrderOut]
    payments: list[PaymentOut]


class AdminOrderOut(OrderOut):
    customer_email: str


class VendorOrderForVendor(VendorOrderOut):
    shipping_name: str
    shipping_phone: str
    shipping_address: str


class StatusUpdateIn(BaseModel):
    status: OrderStatus


# --------------------------------------------------------------------------- vendor / admin
class VendorOut(ORM):
    id: int
    store_name: str
    slug: str
    description: str | None
    phone: str | None
    gstin: str | None
    status: VendorStatus
    rejection_reason: str | None
    commission_rate: float
    approved_at: UTCDatetime | None
    created_at: UTCDatetime
    owner_email: str | None = None
    owner_name: str | None = None
    product_count: int = 0


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class CommissionRateIn(BaseModel):
    commission_rate: float = Field(ge=0, le=0.5)


class CommissionOut(ORM):
    id: int
    vendor_order_id: int
    vendor_id: int
    rate: float
    gross_amount: float
    amount: float
    status: CommissionStatus
    settlement_id: int | None
    created_at: UTCDatetime


class SettlementRunIn(BaseModel):
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def ordered(self):
        if self.period_end < self.period_start:
            raise ValueError("period_end must be on/after period_start")
        return self


class SettlementOut(ORM):
    id: int
    vendor_id: int
    vendor_name: str | None = None
    period_start: date
    period_end: date
    orders_count: int
    gross_amount: float
    commission_amount: float
    net_payout: float
    status: SettlementStatus
    reference: str | None
    created_at: UTCDatetime
    paid_at: UTCDatetime | None


class MarkPaidIn(BaseModel):
    reference: str = Field(min_length=3, max_length=100)


class EarningsOut(BaseModel):
    gross_sales: float
    commission: float
    net_earnings: float
    settled: float
    pending_settlement: float
    orders_by_status: dict[str, int]
    low_stock: list[dict]


# --------------------------------------------------------------------------- price compare
class PlatformOut(ORM):
    id: int
    name: str
    slug: str
    base_url: str
    color: str


class PlatformPriceOut(BaseModel):
    platform: PlatformOut
    external_title: str
    url: str | None
    price: float
    mrp: float | None
    discount_pct: float | None
    in_stock: bool
    delivery_eta_minutes: int | None
    scraped_at: UTCDatetime
    is_lowest: bool = False


class CompareProductOut(BaseModel):
    id: int
    name: str
    brand: str | None
    quantity_label: str | None
    category: str | None
    image_url: str | None
    prices: list[PlatformPriceOut]
    lowest_price: float | None
    lowest_platform: str | None
    highest_price: float | None
    savings: float | None  # highest - lowest among in-stock offers
    last_updated: UTCDatetime | None


class CompareSearchOut(BaseModel):
    query: str
    pincode: str
    total: int
    items: list[CompareProductOut]


class PricePoint(BaseModel):
    platform: str
    price: float
    in_stock: bool
    scraped_at: UTCDatetime


class CompareDetailOut(CompareProductOut):
    history: list[PricePoint]


class CartCompareItemIn(BaseModel):
    catalog_product_id: int
    quantity: int = Field(gt=0, le=50)


class CartCompareIn(BaseModel):
    items: list[CartCompareItemIn] = Field(min_length=1, max_length=50)


class CartPlatformTotal(BaseModel):
    platform: PlatformOut
    total: float
    available_items: int
    missing_items: list[str]
    max_eta_minutes: int | None
    complete: bool


class CartCompareOut(BaseModel):
    platforms: list[CartPlatformTotal]
    best_complete_platform: str | None
    best_split_total: float  # buy each item at its cheapest platform


class ScrapeRunOut(ORM):
    id: int
    platform_id: int
    mode: str
    status: str
    query_count: int
    items_found: int
    items_matched: int
    error: str | None
    started_at: UTCDatetime
    finished_at: UTCDatetime | None
