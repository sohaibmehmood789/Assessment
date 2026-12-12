"""Checkout, vendor-wise order splitting, commissions and order status workflow.

Checkout flow (single DB transaction):
  1. Lock the inventory rows of every product in the cart (SELECT ... FOR UPDATE
     on Postgres) so two customers can't buy the last unit at the same time.
  2. Validate: product exists, active, vendor approved, enough stock.
  3. Group cart lines by vendor -> one VendorOrder per vendor (order splitting).
  4. Compute commission per VendorOrder using the vendor's commission_rate
     (snapshotted on the row so later rate changes don't rewrite history).
  5. Decrement stock, create Payment (mock gateway) and Commission ledger rows.
"""
import uuid
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import get_settings
from ..models import (
    Commission,
    CommissionStatus,
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentStatus,
    Product,
    User,
    Vendor,
    VendorOrder,
    VendorStatus,
)
from ..schemas import CheckoutIn

CENT = Decimal("0.01")


def money(x: Decimal | float | int) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


# Allowed vendor-order transitions (a tiny state machine).
TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.pending: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.packed, OrderStatus.cancelled},
    OrderStatus.packed: {OrderStatus.shipped, OrderStatus.cancelled},
    OrderStatus.shipped: {OrderStatus.delivered},
    OrderStatus.delivered: set(),
    OrderStatus.cancelled: set(),
}


def place_order(db: Session, customer: User, data: CheckoutIn) -> Order:
    settings = get_settings()
    product_ids = [i.product_id for i in data.items]

    inv_stmt = select(Inventory).where(Inventory.product_id.in_(product_ids)).order_by(Inventory.product_id)
    if not settings.is_sqlite:
        inv_stmt = inv_stmt.with_for_update()  # row locks; ordered to avoid deadlocks
    inventory = {inv.product_id: inv for inv in db.scalars(inv_stmt)}

    products = {
        p.id: p
        for p in db.scalars(
            select(Product).options(selectinload(Product.vendor)).where(Product.id.in_(product_ids))
        )
    }

    errors: list[str] = []
    by_vendor: dict[int, list[tuple[Product, int]]] = defaultdict(list)
    for line in data.items:
        p = products.get(line.product_id)
        if not p or not p.is_active or p.vendor.status != VendorStatus.approved:
            errors.append(f"Product {line.product_id} is not available")
            continue
        inv = inventory.get(p.id)
        available = inv.quantity if inv else 0
        if available < line.quantity:
            errors.append(f"Only {available} left of '{p.name}'")
            continue
        by_vendor[p.vendor_id].append((p, line.quantity))
    if errors:
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"message": "Cart validation failed", "errors": errors})

    order = Order(
        customer_id=customer.id,
        status=OrderStatus.pending,
        subtotal=Decimal("0"),
        delivery_fee=money(settings.delivery_fee),
        total=Decimal("0"),
        shipping_name=data.shipping_name,
        shipping_phone=data.shipping_phone,
        shipping_address=data.shipping_address,
        payment_method=data.payment_method,
    )
    db.add(order)
    db.flush()

    order_subtotal = Decimal("0")
    for vendor_id, lines in by_vendor.items():
        vendor: Vendor = lines[0][0].vendor
        vo_subtotal = sum((money(p.price) * qty for p, qty in lines), Decimal("0"))
        rate = Decimal(str(vendor.commission_rate))
        commission = money(vo_subtotal * rate)
        vo = VendorOrder(
            order_id=order.id,
            vendor_id=vendor_id,
            status=OrderStatus.pending,
            subtotal=money(vo_subtotal),
            commission_rate=rate,
            commission_amount=commission,
            vendor_payout=money(vo_subtotal - commission),
        )
        db.add(vo)
        db.flush()
        for p, qty in lines:
            db.add(
                OrderItem(
                    order_id=order.id,
                    vendor_order_id=vo.id,
                    product_id=p.id,
                    product_name=p.name,
                    unit_price=money(p.price),
                    quantity=qty,
                    line_total=money(money(p.price) * qty),
                )
            )
            inventory[p.id].quantity -= qty
        db.add(
            Commission(
                vendor_order_id=vo.id,
                vendor_id=vendor_id,
                rate=rate,
                gross_amount=money(vo_subtotal),
                amount=commission,
                status=CommissionStatus.accrued,
            )
        )
        order_subtotal += vo_subtotal

    order.subtotal = money(order_subtotal)
    order.total = money(order_subtotal + order.delivery_fee)

    # Mock payment gateway: online methods are captured instantly, COD is collected on delivery.
    online = data.payment_method in ("upi", "card")
    db.add(
        Payment(
            order_id=order.id,
            amount=order.total,
            method=data.payment_method,
            provider="mockpay",
            provider_ref=f"pay_{uuid.uuid4().hex[:14]}" if online else None,
            status=PaymentStatus.captured if online else PaymentStatus.pending,
        )
    )
    if online:
        order.status = OrderStatus.confirmed
        for vo in order.vendor_orders:
            vo.status = OrderStatus.confirmed

    db.commit()
    return load_order(db, order.id)


def load_order(db: Session, order_id: int) -> Order:
    order = db.scalar(
        select(Order)
        .options(
            selectinload(Order.vendor_orders).selectinload(VendorOrder.items),
            selectinload(Order.vendor_orders).selectinload(VendorOrder.vendor),
            selectinload(Order.payments),
            selectinload(Order.customer),
        )
        .where(Order.id == order_id)
    )
    if not order:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


def derive_parent_status(vendor_orders: list[VendorOrder]) -> OrderStatus:
    statuses = {vo.status for vo in vendor_orders}
    if len(statuses) == 1:
        return statuses.pop()
    if statuses <= {OrderStatus.delivered, OrderStatus.cancelled}:
        return OrderStatus.delivered
    return OrderStatus.processing


def update_vendor_order_status(db: Session, vo: VendorOrder, new_status: OrderStatus) -> VendorOrder:
    if new_status not in TRANSITIONS.get(vo.status, set()):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Cannot move order from '{vo.status.value}' to '{new_status.value}'",
        )
    vo.status = new_status
    order = vo.order

    if new_status == OrderStatus.cancelled:
        # Restock, reverse commission, refund this vendor's share if prepaid.
        for item in vo.items:
            if item.product_id:
                inv = db.get(Inventory, item.product_id)
                if inv:
                    inv.quantity += item.quantity
        if vo.commission:
            vo.commission.status = CommissionStatus.reversed
        for pay in order.payments:
            if pay.status in (PaymentStatus.captured, PaymentStatus.partially_refunded):
                pay.refunded_amount = money(Decimal(str(pay.refunded_amount)) + Decimal(str(vo.subtotal)))
                pay.status = (
                    PaymentStatus.refunded
                    if pay.refunded_amount >= Decimal(str(pay.amount))
                    else PaymentStatus.partially_refunded
                )

    if new_status == OrderStatus.delivered:
        for pay in order.payments:
            if pay.method == "cod" and pay.status == PaymentStatus.pending:
                # COD: money is collected per delivered sub-order; mark captured once everything is delivered.
                if all(v.status in (OrderStatus.delivered, OrderStatus.cancelled) for v in order.vendor_orders):
                    pay.status = PaymentStatus.captured

    order.status = derive_parent_status(order.vendor_orders)
    db.commit()
    db.refresh(vo)
    return vo
