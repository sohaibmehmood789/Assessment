"""Customer checkout and order history."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import require_customer
from ..models import Order, OrderStatus, User, VendorOrder
from ..schemas import CheckoutIn, OrderOut
from ..services.orders import load_order, place_order, update_vendor_order_status

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def checkout(data: CheckoutIn, user: User = Depends(require_customer), db: Session = Depends(get_db)):
    return place_order(db, user, data)


@router.get("", response_model=list[OrderOut])
def my_orders(user: User = Depends(require_customer), db: Session = Depends(get_db)):
    return db.scalars(
        select(Order)
        .options(
            selectinload(Order.vendor_orders).selectinload(VendorOrder.items),
            selectinload(Order.vendor_orders).selectinload(VendorOrder.vendor),
            selectinload(Order.payments),
        )
        .where(Order.customer_id == user.id)
        .order_by(Order.created_at.desc())
    ).all()


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(require_customer), db: Session = Depends(get_db)):
    order = load_order(db, order_id)
    if order.customer_id != user.id:
        raise HTTPException(404, "Order not found")
    return order


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: int, user: User = Depends(require_customer), db: Session = Depends(get_db)):
    """Customer may cancel sub-orders that have not been shipped yet."""
    order = load_order(db, order_id)
    if order.customer_id != user.id:
        raise HTTPException(404, "Order not found")
    cancellable = [vo for vo in order.vendor_orders if vo.status in (OrderStatus.pending, OrderStatus.confirmed)]
    if not cancellable:
        raise HTTPException(422, "Nothing left to cancel (already packed/shipped)")
    for vo in cancellable:
        update_vendor_order_status(db, vo, OrderStatus.cancelled)
    return load_order(db, order_id)
