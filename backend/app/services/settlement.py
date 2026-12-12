"""Vendor payout settlement.

A settlement batches every *accrued* commission whose vendor order was
*delivered* within [period_start, period_end] (delivered = no more cancellation
risk). net_payout = gross - commission. Commissions are then marked settled and
linked to the settlement so nothing is ever paid twice.

In production this would be triggered by a weekly cron and the payout made via
Razorpay Route / Cashfree Payouts (or bank NEFT), storing the UTR in `reference`.
"""
from collections import defaultdict
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Commission, CommissionStatus, OrderStatus, Settlement, VendorOrder
from .orders import money


def run_settlement(db: Session, period_start: date, period_end: date) -> list[Settlement]:
    start = datetime.combine(period_start, time.min, tzinfo=UTC)
    end = datetime.combine(period_end, time.max, tzinfo=UTC)

    rows = db.scalars(
        select(Commission)
        .join(VendorOrder, Commission.vendor_order_id == VendorOrder.id)
        .options(selectinload(Commission.vendor_order))
        .where(
            Commission.status == CommissionStatus.accrued,
            Commission.settlement_id.is_(None),
            VendorOrder.status == OrderStatus.delivered,
            VendorOrder.updated_at >= start,
            VendorOrder.updated_at <= end,
        )
    ).all()

    grouped: dict[int, list[Commission]] = defaultdict(list)
    for c in rows:
        grouped[c.vendor_id].append(c)

    created: list[Settlement] = []
    for vendor_id, comms in grouped.items():
        gross = sum((Decimal(str(c.gross_amount)) for c in comms), Decimal("0"))
        fee = sum((Decimal(str(c.amount)) for c in comms), Decimal("0"))
        s = Settlement(
            vendor_id=vendor_id,
            period_start=period_start,
            period_end=period_end,
            orders_count=len(comms),
            gross_amount=money(gross),
            commission_amount=money(fee),
            net_payout=money(gross - fee),
        )
        db.add(s)
        db.flush()
        for c in comms:
            c.settlement_id = s.id
            c.status = CommissionStatus.settled
        created.append(s)
    db.commit()
    return created
