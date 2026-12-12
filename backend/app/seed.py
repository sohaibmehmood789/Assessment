"""Demo data: 1 admin, 2 approved vendors + 1 pending, 1 customer, 6 categories,
12 marketplace products, a delivered order (for settlement demo) and the
price-comparison catalogue (via the mock pipeline).

    python -m app.seed          # idempotent: skips if users already exist
    python -m app.seed --reset  # drop & recreate all tables first (DANGER)
"""
import argparse
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine
from .models import Category, Inventory, OrderStatus, Product, Role, User, Vendor, VendorStatus
from .schemas import CartItemIn, CheckoutIn
from .security import hash_password
from .services.orders import place_order, update_vendor_order_status
from .services.serializers import slugify

log = logging.getLogger("seed")

DEMO_PASSWORD = "Password123!"

CATEGORIES = ["Dairy & Eggs", "Staples", "Snacks", "Beverages", "Fruits & Vegetables", "Personal Care"]

VENDORS = [
    {
        "email": "freshmart@demo.com", "full_name": "Ravi Kumar", "store_name": "FreshMart Grocers",
        "phone": "9876543210", "status": VendorStatus.approved, "rate": 0.10,
        "description": "Neighbourhood grocery store with farm-fresh dairy and staples.",
        "products": [
            ("Amul Taaza Toned Milk", "Dairy & Eggs", "500 ml", 33, 34, 120),
            ("Farm Fresh Brown Eggs (6 pcs)", "Dairy & Eggs", "6 pcs", 72, 80, 40),
            ("Aashirvaad Shudh Chakki Atta", "Staples", "5 kg", 255, 310, 25),
            ("Tata Salt Iodised", "Staples", "1 kg", 26, 30, 200),
            ("Fresh Bananas (Robusta)", "Fruits & Vegetables", "1 dozen", 60, 70, 30),
            ("Onion", "Fruits & Vegetables", "1 kg", 38, 45, 3),
        ],
    },
    {
        "email": "dailyneeds@demo.com", "full_name": "Priya Sharma", "store_name": "Daily Needs Mart",
        "phone": "9123456780", "status": VendorStatus.approved, "rate": 0.12,
        "description": "Snacks, beverages and personal care delivered fast.",
        "products": [
            ("Maggi 2-Minute Masala Noodles", "Snacks", "70 g", 14, 15, 300),
            ("Lay's India's Magic Masala Chips", "Snacks", "52 g", 20, 20, 150),
            ("Coca-Cola Soft Drink", "Beverages", "750 ml", 38, 45, 80),
            ("Tata Tea Gold", "Beverages", "250 g", 145, 165, 60),
            ("Fortune Sunlite Sunflower Oil", "Staples", "1 L", 142, 175, 45),
            ("Dove Cream Beauty Bathing Bar", "Personal Care", "3 x 100 g", 165, 192, 0),
        ],
    },
    {
        "email": "newstore@demo.com", "full_name": "Arjun Mehta", "store_name": "Organic Basket",
        "phone": "9988776655", "status": VendorStatus.pending, "rate": 0.10,
        "description": "Certified organic produce (awaiting admin approval).",
        "products": [],
    },
]


def seed(db: Session) -> None:
    if db.scalar(select(User.id).limit(1)):
        log.info("database already seeded - skipping")
        return

    db.add(User(email="admin@demo.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Platform Admin", role=Role.admin))
    customer = User(email="customer@demo.com", password_hash=hash_password(DEMO_PASSWORD), full_name="Ananya Rao", role=Role.customer)
    db.add(customer)

    cats = {name: Category(name=name, slug=slugify(name)) for name in CATEGORIES}
    db.add_all(cats.values())
    db.flush()

    products: list[Product] = []
    for spec in VENDORS:
        u = User(email=spec["email"], password_hash=hash_password(DEMO_PASSWORD), full_name=spec["full_name"], role=Role.vendor)
        db.add(u)
        db.flush()
        v = Vendor(
            user_id=u.id, store_name=spec["store_name"], slug=slugify(spec["store_name"]), phone=spec["phone"],
            description=spec["description"], status=spec["status"], commission_rate=spec["rate"],
        )
        db.add(v)
        db.flush()
        for name, cat, unit, price, mrp, stock in spec["products"]:
            p = Product(
                vendor_id=v.id, category_id=cats[cat].id, name=name, unit=unit, price=price, mrp=mrp,
                description=f"{name} ({unit}) sold by {spec['store_name']}.",
            )
            p.inventory = Inventory(quantity=stock)
            db.add(p)
            products.append(p)
    db.commit()

    # A multi-vendor order that has been delivered -> shows splitting, commissions and settlement.
    by_name = {p.name: p for p in products}
    order = place_order(
        db,
        customer,
        CheckoutIn(
            items=[
                CartItemIn(product_id=by_name["Amul Taaza Toned Milk"].id, quantity=2),
                CartItemIn(product_id=by_name["Tata Salt Iodised"].id, quantity=1),
                CartItemIn(product_id=by_name["Maggi 2-Minute Masala Noodles"].id, quantity=4),
            ],
            shipping_name="Ananya Rao",
            shipping_phone="9000000001",
            shipping_address="12, 3rd Cross, Indiranagar, Bengaluru 560038",
            payment_method="upi",
        ),
    )
    for vo in order.vendor_orders:
        for st in (OrderStatus.packed, OrderStatus.shipped, OrderStatus.delivered):
            update_vendor_order_status(db, vo, st)

    # A second, still-open order so vendors have something to process.
    place_order(
        db,
        customer,
        CheckoutIn(
            items=[
                CartItemIn(product_id=by_name["Fresh Bananas (Robusta)"].id, quantity=1),
                CartItemIn(product_id=by_name["Coca-Cola Soft Drink"].id, quantity=2),
            ],
            shipping_name="Ananya Rao",
            shipping_phone="9000000001",
            shipping_address="12, 3rd Cross, Indiranagar, Bengaluru 560038",
            payment_method="cod",
        ),
    )

    from scraper.pipeline import run_pipeline

    run_pipeline(db, mode="mock", jitter=False)  # exact sample prices from the assessment
    log.info("seed complete")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    if args.reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)


if __name__ == "__main__":
    main()
