"""Vendor dashboard API: own products, inventory, sub-orders and earnings."""
from collections import Counter
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import get_approved_vendor, get_vendor
from ..models import (
    Category,
    Commission,
    CommissionStatus,
    Inventory,
    OrderStatus,
    Product,
    Vendor,
    VendorOrder,
)
from ..schemas import (
    EarningsOut,
    InventoryIn,
    ProductIn,
    ProductOut,
    ProductUpdate,
    StatusUpdateIn,
    VendorOrderForVendor,
    VendorOut,
)
from ..services.orders import update_vendor_order_status
from ..services.serializers import product_out, vendor_order_for_vendor

router = APIRouter(prefix="/api/vendor", tags=["vendor"])


def _own_product(db: Session, vendor: Vendor, product_id: int) -> Product:
    p = db.scalar(
        select(Product)
        .options(selectinload(Product.inventory), selectinload(Product.category), selectinload(Product.vendor))
        .where(Product.id == product_id, Product.vendor_id == vendor.id)
    )
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return p


def _check_category(db: Session, category_id: int | None):
    if category_id is not None and not db.get(Category, category_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown category_id")


@router.get("/me", response_model=VendorOut)
def vendor_profile(vendor: Vendor = Depends(get_vendor)):
    """Works for pending vendors too, so they can see their approval status."""
    return vendor


@router.get("/products", response_model=list[ProductOut])
def my_products(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Product)
        .options(selectinload(Product.inventory), selectinload(Product.category), selectinload(Product.vendor))
        .where(Product.vendor_id == vendor.id)
        .order_by(Product.created_at.desc())
    ).all()
    return [product_out(p) for p in rows]


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductIn, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    _check_category(db, data.category_id)
    p = Product(vendor_id=vendor.id, **data.model_dump(exclude={"stock"}))
    p.inventory = Inventory(quantity=data.stock)
    db.add(p)
    db.commit()
    return product_out(_own_product(db, vendor, p.id))


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int, data: ProductUpdate, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)
):
    p = _own_product(db, vendor, product_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        _check_category(db, changes["category_id"])
    stock = changes.pop("stock", None)
    for k, v in changes.items():
        setattr(p, k, v)
    if p.mrp is not None and p.mrp < p.price:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "mrp must be >= price")
    if stock is not None:
        if p.inventory is None:
            p.inventory = Inventory(quantity=stock)
        else:
            p.inventory.quantity = stock
    db.commit()
    return product_out(_own_product(db, vendor, product_id))


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    p = _own_product(db, vendor, product_id)
    # Order items keep a name/price snapshot and product_id is SET NULL, so history survives.
    db.delete(p)
    db.commit()


@router.put("/products/{product_id}/inventory", response_model=ProductOut)
def set_inventory(
    product_id: int, data: InventoryIn, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)
):
    p = _own_product(db, vendor, product_id)
    if p.inventory is None:
        p.inventory = Inventory(quantity=0)
    p.inventory.quantity = data.quantity
    if data.low_stock_threshold is not None:
        p.inventory.low_stock_threshold = data.low_stock_threshold
    db.commit()
    return product_out(_own_product(db, vendor, product_id))


@router.get("/orders", response_model=list[VendorOrderForVendor])
def my_orders(
    status_filter: OrderStatus | None = Query(None, alias="status"),
    vendor: Vendor = Depends(get_approved_vendor),
    db: Session = Depends(get_db),
):
    stmt = (
        select(VendorOrder)
        .options(selectinload(VendorOrder.items), selectinload(VendorOrder.vendor), selectinload(VendorOrder.order))
        .where(VendorOrder.vendor_id == vendor.id)
        .order_by(VendorOrder.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(VendorOrder.status == status_filter)
    return [vendor_order_for_vendor(vo) for vo in db.scalars(stmt)]


@router.patch("/orders/{vendor_order_id}/status", response_model=VendorOrderForVendor)
def set_order_status(
    vendor_order_id: int,
    data: StatusUpdateIn,
    vendor: Vendor = Depends(get_approved_vendor),
    db: Session = Depends(get_db),
):
    vo = db.scalar(
        select(VendorOrder)
        .options(selectinload(VendorOrder.order), selectinload(VendorOrder.items))
        .where(VendorOrder.id == vendor_order_id, VendorOrder.vendor_id == vendor.id)
    )
    if not vo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    vo = update_vendor_order_status(db, vo, data.status)
    return vendor_order_for_vendor(vo)


@router.get("/earnings", response_model=EarningsOut)
def earnings(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    vos = db.scalars(select(VendorOrder).where(VendorOrder.vendor_id == vendor.id)).all()
    live = [vo for vo in vos if vo.status != OrderStatus.cancelled]
    gross = sum((Decimal(str(v.subtotal)) for v in live), Decimal("0"))
    fee = sum((Decimal(str(v.commission_amount)) for v in live), Decimal("0"))

    comms = db.scalars(select(Commission).where(Commission.vendor_id == vendor.id)).all()
    settled = sum(
        (Decimal(str(c.gross_amount)) - Decimal(str(c.amount)) for c in comms if c.status == CommissionStatus.settled),
        Decimal("0"),
    )
    low = db.execute(
        select(Product.id, Product.name, Inventory.quantity)
        .join(Inventory, Inventory.product_id == Product.id)
        .where(Product.vendor_id == vendor.id, Inventory.quantity <= Inventory.low_stock_threshold)
    ).all()
    return EarningsOut(
        gross_sales=float(gross),
        commission=float(fee),
        net_earnings=float(gross - fee),
        settled=float(settled),
        pending_settlement=float(gross - fee - settled),
        orders_by_status=dict(Counter(v.status.value for v in vos)),
        low_stock=[{"id": r.id, "name": r.name, "quantity": r.quantity} for r in low],
    )
