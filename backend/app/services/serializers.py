"""Small helpers that turn ORM objects into response schemas with computed fields."""
import re

from ..models import Order, Product, VendorOrder
from ..schemas import AdminOrderOut, OrderOut, ProductOut, VendorOrderForVendor


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:120] or "item"


def product_out(p: Product) -> ProductOut:
    out = ProductOut.model_validate(p)
    out.stock = p.inventory.quantity if p.inventory else 0
    if p.mrp and p.mrp > p.price:
        out.discount_pct = round((float(p.mrp) - float(p.price)) / float(p.mrp) * 100, 1)
    return out


def order_out(o: Order) -> OrderOut:
    return OrderOut.model_validate(o)


def admin_order_out(o: Order) -> AdminOrderOut:
    data = OrderOut.model_validate(o).model_dump()
    return AdminOrderOut(**data, customer_email=o.customer.email)


def vendor_order_for_vendor(vo: VendorOrder) -> VendorOrderForVendor:
    from ..schemas import VendorOrderOut

    data = VendorOrderOut.model_validate(vo).model_dump()
    return VendorOrderForVendor(
        **data,
        shipping_name=vo.order.shipping_name,
        shipping_phone=vo.order.shipping_phone,
        shipping_address=vo.order.shipping_address,
    )
