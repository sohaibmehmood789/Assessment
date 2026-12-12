"""Public marketplace catalogue: product listing/search/filter and categories."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Category, Inventory, Product, Vendor, VendorStatus
from ..schemas import CategoryOut, ProductOut, ProductPage, VendorBrief
from ..services.serializers import product_out

router = APIRouter(prefix="/api", tags=["catalog"])


def visible_products():
    """Only active products of approved vendors are visible to customers."""
    return (
        select(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .where(Product.is_active.is_(True), Vendor.status == VendorStatus.approved)
    )


@router.get("/products", response_model=ProductPage)
def list_products(
    q: str | None = Query(None, max_length=100),
    category: str | None = Query(None, description="category slug"),
    vendor: str | None = Query(None, description="vendor slug"),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    in_stock: bool = False,
    sort: Literal["newest", "price_asc", "price_desc", "name"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = visible_products()
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.description.ilike(like)))
    if category:
        stmt = stmt.join(Category, Product.category_id == Category.id).where(Category.slug == category)
    if vendor:
        stmt = stmt.where(Vendor.slug == vendor)
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if in_stock:
        stmt = stmt.join(Inventory, Inventory.product_id == Product.id).where(Inventory.quantity > 0)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "newest": Product.created_at.desc(),
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "name": Product.name.asc(),
    }[sort]
    rows = db.scalars(
        stmt.options(selectinload(Product.inventory), selectinload(Product.category), selectinload(Product.vendor))
        .order_by(order, Product.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ProductPage(total=total, page=page, page_size=page_size, items=[product_out(p) for p in rows])


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.scalar(
        visible_products()
        .options(selectinload(Product.inventory), selectinload(Product.category), selectinload(Product.vendor))
        .where(Product.id == product_id)
    )
    if not p:
        raise HTTPException(404, "Product not found")
    return product_out(p)


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.get("/vendors", response_model=list[VendorBrief])
def list_public_vendors(db: Session = Depends(get_db)):
    return db.scalars(select(Vendor).where(Vendor.status == VendorStatus.approved).order_by(Vendor.store_name)).all()
