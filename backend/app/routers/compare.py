"""Quick-commerce price comparison API (Blinkit / Zepto / Instamart / BigBasket)."""
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..config import get_settings
from ..database import get_db
from ..models import CatalogProduct, Platform, PriceSnapshot, ProductPrice
from ..schemas import (
    CartCompareIn,
    CartCompareOut,
    CartPlatformTotal,
    CompareDetailOut,
    CompareProductOut,
    CompareSearchOut,
    PlatformOut,
    PlatformPriceOut,
    PricePoint,
)

router = APIRouter(prefix="/api", tags=["price-compare"])

SortKey = Literal["relevance", "price_asc", "price_desc", "savings", "discount", "eta"]


def build_compare(cp: CatalogProduct, pincode: str, platforms: set[str] | None, in_stock_only: bool) -> CompareProductOut:
    offers = [
        pp
        for pp in cp.prices
        if pp.pincode == pincode
        and pp.platform.is_active
        and (not platforms or pp.platform.slug in platforms)
        and (pp.in_stock or not in_stock_only)
    ]
    in_stock = [o for o in offers if o.in_stock]
    lowest = min(in_stock, key=lambda o: (o.price, o.delivery_eta_minutes or 999), default=None)
    highest = max(in_stock, key=lambda o: o.price, default=None)

    prices = sorted(
        (
            PlatformPriceOut(
                platform=PlatformOut.model_validate(o.platform),
                external_title=o.external_title,
                url=o.url,
                price=float(o.price),
                mrp=float(o.mrp) if o.mrp is not None else None,
                discount_pct=o.discount_pct,
                in_stock=o.in_stock,
                delivery_eta_minutes=o.delivery_eta_minutes,
                scraped_at=o.scraped_at,
                # Ties: every in-stock offer at the lowest price is highlighted.
                is_lowest=bool(lowest and o.in_stock and o.price == lowest.price),
            )
            for o in offers
        ),
        key=lambda x: (not x.in_stock, x.price),
    )
    return CompareProductOut(
        id=cp.id,
        name=cp.name,
        brand=cp.brand,
        quantity_label=cp.quantity_label,
        category=cp.category,
        image_url=cp.image_url,
        prices=prices,
        lowest_price=float(lowest.price) if lowest else None,
        lowest_platform=lowest.platform.name if lowest else None,
        highest_price=float(highest.price) if highest else None,
        savings=float(highest.price - lowest.price) if lowest and highest else None,
        last_updated=max((o.scraped_at for o in offers), default=None),
    )


def _load(db: Session, q: str | None):
    stmt = select(CatalogProduct).options(selectinload(CatalogProduct.prices).selectinload(ProductPrice.platform))
    if q:
        for token in q.lower().split():
            like = f"%{token}%"
            stmt = stmt.where(
                or_(CatalogProduct.name.ilike(like), CatalogProduct.brand.ilike(like), CatalogProduct.category.ilike(like))
            )
    return db.scalars(stmt.order_by(CatalogProduct.name)).all()


@router.get("/platforms", response_model=list[PlatformOut])
def platforms(db: Session = Depends(get_db)):
    return db.scalars(select(Platform).where(Platform.is_active.is_(True)).order_by(Platform.id)).all()


@router.get("/compare/search", response_model=CompareSearchOut)
def search(
    q: str = Query("", max_length=100, description="product name, brand or category"),
    pincode: str | None = Query(None, pattern=r"^\d{6}$"),
    platforms: str | None = Query(None, description="comma separated platform slugs"),
    in_stock_only: bool = False,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    sort: SortKey = "relevance",
    db: Session = Depends(get_db),
):
    pin = pincode or get_settings().scraper_pincode
    plat = {p.strip() for p in platforms.split(",") if p.strip()} if platforms else None
    items = [build_compare(cp, pin, plat, in_stock_only) for cp in _load(db, q.strip() or None)]
    items = [i for i in items if i.prices]
    if min_price is not None:
        items = [i for i in items if i.lowest_price is not None and i.lowest_price >= min_price]
    if max_price is not None:
        items = [i for i in items if i.lowest_price is not None and i.lowest_price <= max_price]

    inf = float("inf")
    sorters = {
        "price_asc": lambda i: i.lowest_price if i.lowest_price is not None else inf,
        "price_desc": lambda i: -(i.lowest_price or 0),
        "savings": lambda i: -(i.savings or 0),
        "discount": lambda i: -max((p.discount_pct or 0 for p in i.prices), default=0),
        "eta": lambda i: min((p.delivery_eta_minutes or 999 for p in i.prices if p.in_stock), default=999),
    }
    if sort in sorters:
        items.sort(key=sorters[sort])
    return CompareSearchOut(query=q, pincode=pin, total=len(items), items=items)


@router.get("/compare/products/{product_id}", response_model=CompareDetailOut)
def detail(product_id: int, pincode: str | None = Query(None, pattern=r"^\d{6}$"), db: Session = Depends(get_db)):
    pin = pincode or get_settings().scraper_pincode
    cp = db.scalar(
        select(CatalogProduct)
        .options(selectinload(CatalogProduct.prices).selectinload(ProductPrice.platform))
        .where(CatalogProduct.id == product_id)
    )
    if not cp:
        raise HTTPException(404, "Product not found")
    base = build_compare(cp, pin, None, False)
    names = {p.id: p.name for p in db.scalars(select(Platform))}
    hist = db.scalars(
        select(PriceSnapshot)
        .where(PriceSnapshot.catalog_product_id == cp.id, PriceSnapshot.pincode == pin)
        .order_by(PriceSnapshot.scraped_at.desc())
        .limit(200)
    ).all()
    return CompareDetailOut(
        **base.model_dump(),
        history=[
            PricePoint(platform=names.get(h.platform_id, "?"), price=float(h.price), in_stock=h.in_stock, scraped_at=h.scraped_at)
            for h in reversed(hist)
        ],
    )


@router.post("/compare/cart", response_model=CartCompareOut)
def compare_cart(data: CartCompareIn, pincode: str | None = Query(None, pattern=r"^\d{6}$"), db: Session = Depends(get_db)):
    """Total basket cost per platform - in quick commerce users buy a cart, not one item."""
    pin = pincode or get_settings().scraper_pincode
    ids = [i.catalog_product_id for i in data.items]
    qty = {i.catalog_product_id: i.quantity for i in data.items}
    products = {
        cp.id: cp
        for cp in db.scalars(
            select(CatalogProduct)
            .options(selectinload(CatalogProduct.prices).selectinload(ProductPrice.platform))
            .where(CatalogProduct.id.in_(ids))
        )
    }
    missing_ids = set(ids) - products.keys()
    if missing_ids:
        raise HTTPException(404, f"Unknown catalog products: {sorted(missing_ids)}")

    all_platforms = db.scalars(select(Platform).where(Platform.is_active.is_(True))).all()
    totals: dict[int, float] = defaultdict(float)
    available: dict[int, int] = defaultdict(int)
    missing: dict[int, list[str]] = defaultdict(list)
    eta: dict[int, int] = {}
    best_split = 0.0

    for pid in ids:
        cp = products[pid]
        offers = {pp.platform_id: pp for pp in cp.prices if pp.pincode == pin and pp.in_stock}
        if offers:
            best_split += min(float(o.price) for o in offers.values()) * qty[pid]
        for plat in all_platforms:
            o = offers.get(plat.id)
            if o:
                totals[plat.id] += float(o.price) * qty[pid]
                available[plat.id] += 1
                if o.delivery_eta_minutes:
                    eta[plat.id] = max(eta.get(plat.id, 0), o.delivery_eta_minutes)
            else:
                missing[plat.id].append(cp.name)

    rows = [
        CartPlatformTotal(
            platform=PlatformOut.model_validate(p),
            total=round(totals[p.id], 2),
            available_items=available[p.id],
            missing_items=missing[p.id],
            max_eta_minutes=eta.get(p.id),
            complete=not missing[p.id],
        )
        for p in all_platforms
    ]
    rows.sort(key=lambda r: (not r.complete, r.total))
    best = next((r.platform.name for r in rows if r.complete), None)
    return CartCompareOut(platforms=rows, best_complete_platform=best, best_split_total=round(best_split, 2))
