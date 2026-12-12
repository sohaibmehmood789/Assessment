"""Admin API: vendor approval, product/category moderation, orders, commissions,
settlements and the price-pipeline trigger."""
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import require_admin
from ..models import (
    Category,
    Commission,
    CommissionStatus,
    Order,
    OrderStatus,
    Product,
    ScrapeRun,
    Settlement,
    SettlementStatus,
    User,
    Vendor,
    VendorOrder,
    VendorStatus,
)
from ..schemas import (
    AdminOrderOut,
    CategoryIn,
    CategoryOut,
    CommissionOut,
    CommissionRateIn,
    MarkPaidIn,
    ProductOut,
    ProductUpdate,
    RejectIn,
    ScrapeRunOut,
    SettlementOut,
    SettlementRunIn,
    VendorOut,
)
from ..services.serializers import admin_order_out, product_out, slugify
from ..services.settlement import run_settlement

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# --------------------------------------------------------------------------- vendors
def _vendor_out(db: Session, v: Vendor) -> VendorOut:
    out = VendorOut.model_validate(v)
    out.owner_email = v.user.email
    out.owner_name = v.user.full_name
    out.product_count = db.scalar(select(func.count(Product.id)).where(Product.vendor_id == v.id)) or 0
    return out


def _get_vendor(db: Session, vendor_id: int) -> Vendor:
    v = db.scalar(select(Vendor).options(selectinload(Vendor.user)).where(Vendor.id == vendor_id))
    if not v:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vendor not found")
    return v


@router.get("/vendors", response_model=list[VendorOut])
def list_vendors(status_filter: VendorStatus | None = Query(None, alias="status"), db: Session = Depends(get_db)):
    stmt = select(Vendor).options(selectinload(Vendor.user)).order_by(Vendor.created_at.desc())
    if status_filter:
        stmt = stmt.where(Vendor.status == status_filter)
    return [_vendor_out(db, v) for v in db.scalars(stmt)]


@router.post("/vendors/{vendor_id}/approve", response_model=VendorOut)
def approve_vendor(vendor_id: int, db: Session = Depends(get_db)):
    v = _get_vendor(db, vendor_id)
    v.status = VendorStatus.approved
    v.rejection_reason = None
    v.approved_at = datetime.now(UTC)
    db.commit()
    return _vendor_out(db, v)


@router.post("/vendors/{vendor_id}/reject", response_model=VendorOut)
def reject_vendor(vendor_id: int, data: RejectIn, db: Session = Depends(get_db)):
    v = _get_vendor(db, vendor_id)
    v.status = VendorStatus.rejected
    v.rejection_reason = data.reason
    db.commit()
    return _vendor_out(db, v)


@router.post("/vendors/{vendor_id}/suspend", response_model=VendorOut)
def suspend_vendor(vendor_id: int, db: Session = Depends(get_db)):
    v = _get_vendor(db, vendor_id)
    v.status = VendorStatus.suspended  # their products disappear from the storefront immediately
    db.commit()
    return _vendor_out(db, v)


@router.patch("/vendors/{vendor_id}/commission", response_model=VendorOut)
def set_commission(vendor_id: int, data: CommissionRateIn, db: Session = Depends(get_db)):
    v = _get_vendor(db, vendor_id)
    v.commission_rate = Decimal(str(data.commission_rate))  # applies to future orders only
    db.commit()
    return _vendor_out(db, v)


# --------------------------------------------------------------------------- products
@router.get("/products", response_model=list[ProductOut])
def all_products(q: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Product).options(
        selectinload(Product.inventory), selectinload(Product.category), selectinload(Product.vendor)
    )
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    return [product_out(p) for p in db.scalars(stmt.order_by(Product.id))]


@router.patch("/products/{product_id}", response_model=ProductOut)
def moderate_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    changes = data.model_dump(exclude_unset=True)
    stock = changes.pop("stock", None)
    for k, v in changes.items():
        setattr(p, k, v)
    if stock is not None and p.inventory:
        p.inventory.quantity = stock
    db.commit()
    db.refresh(p)
    return product_out(p)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    db.delete(p)
    db.commit()


# --------------------------------------------------------------------------- categories
@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(data: CategoryIn, db: Session = Depends(get_db)):
    c = Category(name=data.name.strip(), slug=slugify(data.name), parent_id=data.parent_id)
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists") from None
    return c


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, data: CategoryIn, db: Session = Depends(get_db)):
    c = db.get(Category, category_id)
    if not c:
        raise HTTPException(404, "Category not found")
    if data.parent_id == c.id:
        raise HTTPException(422, "Category cannot be its own parent")
    c.name, c.slug, c.parent_id = data.name.strip(), slugify(data.name), data.parent_id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category name already in use") from None
    return c


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    c = db.get(Category, category_id)
    if not c:
        raise HTTPException(404, "Category not found")
    db.delete(c)  # products.category_id is ON DELETE SET NULL
    db.commit()


# --------------------------------------------------------------------------- orders & money
@router.get("/orders", response_model=list[AdminOrderOut])
def all_orders(status_filter: OrderStatus | None = Query(None, alias="status"), db: Session = Depends(get_db)):
    stmt = (
        select(Order)
        .options(
            selectinload(Order.vendor_orders).selectinload(VendorOrder.items),
            selectinload(Order.vendor_orders).selectinload(VendorOrder.vendor),
            selectinload(Order.payments),
            selectinload(Order.customer),
        )
        .order_by(Order.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    return [admin_order_out(o) for o in db.scalars(stmt)]


@router.get("/commissions", response_model=list[CommissionOut])
def commissions(status_filter: CommissionStatus | None = Query(None, alias="status"), db: Session = Depends(get_db)):
    stmt = select(Commission).order_by(Commission.created_at.desc())
    if status_filter:
        stmt = stmt.where(Commission.status == status_filter)
    return db.scalars(stmt).all()


def _settlement_out(s: Settlement) -> SettlementOut:
    out = SettlementOut.model_validate(s)
    out.vendor_name = s.vendor.store_name if s.vendor else None
    return out


@router.post("/settlements/run", response_model=list[SettlementOut])
def settle(data: SettlementRunIn, db: Session = Depends(get_db)):
    return [_settlement_out(s) for s in run_settlement(db, data.period_start, data.period_end)]


@router.get("/settlements", response_model=list[SettlementOut])
def settlements(db: Session = Depends(get_db)):
    rows = db.scalars(select(Settlement).options(selectinload(Settlement.vendor)).order_by(Settlement.id.desc()))
    return [_settlement_out(s) for s in rows]


@router.post("/settlements/{settlement_id}/mark-paid", response_model=SettlementOut)
def mark_paid(settlement_id: int, data: MarkPaidIn, db: Session = Depends(get_db)):
    s = db.get(Settlement, settlement_id)
    if not s:
        raise HTTPException(404, "Settlement not found")
    if s.status == SettlementStatus.paid:
        raise HTTPException(409, "Already paid")
    s.status, s.reference, s.paid_at = SettlementStatus.paid, data.reference, datetime.now(UTC)
    db.commit()
    return _settlement_out(s)


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    live = VendorOrder.status != OrderStatus.cancelled
    return {
        "users": db.scalar(select(func.count(User.id))),
        "vendors": {
            s.value: db.scalar(select(func.count(Vendor.id)).where(Vendor.status == s)) for s in VendorStatus
        },
        "products": db.scalar(select(func.count(Product.id))),
        "orders": db.scalar(select(func.count(Order.id))),
        "gmv": float(db.scalar(select(func.coalesce(func.sum(VendorOrder.subtotal), 0)).where(live)) or 0),
        "commission_earned": float(
            db.scalar(select(func.coalesce(func.sum(VendorOrder.commission_amount), 0)).where(live)) or 0
        ),
    }


# --------------------------------------------------------------------------- price pipeline
@router.post("/scrape/refresh", status_code=status.HTTP_202_ACCEPTED)
def trigger_refresh(background: BackgroundTasks):
    """Kick off a price refresh in the background (the scheduler does this on a timer)."""
    from scraper.pipeline import run_pipeline_sync

    background.add_task(run_pipeline_sync)
    return {"status": "queued"}


@router.get("/scrape/runs", response_model=list[ScrapeRunOut])
def scrape_runs(limit: int = Query(20, le=200), db: Session = Depends(get_db)):
    return db.scalars(select(ScrapeRun).order_by(ScrapeRun.id.desc()).limit(limit)).all()
