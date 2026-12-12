"""Parsing helpers: turn arbitrary JSON API responses / HTML into RawListings.

Quick-commerce web apps are SPAs. The product data almost always arrives as
JSON (XHR/fetch responses, or embedded in the HTML as __NEXT_DATA__ / JSON-LD).
Instead of hard-coding a brittle path like data.widgets[3].items[*].product,
`find_products` walks the JSON tree and picks out any dict that *looks like* a
product (has a name-like key and a price-like key). Field aliases are
configurable per platform, so a schema change usually needs a one-line fix.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from bs4 import BeautifulSoup

from .base import RawListing

NAME_KEYS = ("name", "product_name", "display_name", "title", "productName")
PRICE_KEYS = ("price", "selling_price", "sellingPrice", "offer_price", "discounted_price", "sp", "discountedSellingPrice")
MRP_KEYS = ("mrp", "max_retail_price", "maxRetailPrice", "original_price", "marked_price")
ID_KEYS = ("product_id", "productId", "id", "sku", "skuId", "prid")
IMAGE_KEYS = ("image_url", "imageUrl", "image", "thumbnail", "images")
STOCK_KEYS = ("in_stock", "inStock", "available", "is_available", "isAvailable")
OOS_KEYS = ("out_of_stock", "outOfStock", "is_sold_out", "soldOut")
QTY_KEYS = ("unit", "quantity", "pack_size", "packSize", "weight")


@dataclass
class FieldMap:
    name: tuple[str, ...] = NAME_KEYS
    price: tuple[str, ...] = PRICE_KEYS
    mrp: tuple[str, ...] = MRP_KEYS
    id: tuple[str, ...] = ID_KEYS
    image: tuple[str, ...] = IMAGE_KEYS
    in_stock: tuple[str, ...] = STOCK_KEYS
    out_of_stock: tuple[str, ...] = OOS_KEYS
    qty: tuple[str, ...] = QTY_KEYS
    price_divisor: float = 1.0  # some APIs send paise (x100) instead of rupees
    url_template: str | None = None  # e.g. "https://example.com/p/{id}"
    extra: dict[str, Any] = field(default_factory=dict)


def _first(d: dict, keys: tuple[str, ...]) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v)
    if isinstance(v, str):
        cleaned = v.replace("₹", "").replace(",", "").replace("Rs.", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    if isinstance(v, dict):  # {"value": 34, "currency": "INR"}
        return _num(_first(v, ("value", "amount", "price")))
    return None


def _image(v: Any) -> str | None:
    if isinstance(v, str):
        return v
    if isinstance(v, list) and v:
        return _image(v[0])
    if isinstance(v, dict):
        return _first(v, ("url", "path", "src", "image_url"))
    return None


def walk(obj: Any) -> Iterator[dict]:
    """Yield every dict in a JSON tree (iterative DFS, safe on deep payloads)."""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            yield cur
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)


def find_products(payload: Any, platform: str, fm: FieldMap | None = None) -> list[RawListing]:
    fm = fm or FieldMap()
    out: dict[str, RawListing] = {}
    for d in walk(payload):
        name = _first(d, fm.name)
        price = _num(_first(d, fm.price))
        if not isinstance(name, str) or price is None or price <= 0:
            continue
        price /= fm.price_divisor
        mrp = _num(_first(d, fm.mrp))
        mrp = mrp / fm.price_divisor if mrp else None
        stock_v = _first(d, fm.in_stock)
        oos_v = _first(d, fm.out_of_stock)
        in_stock = bool(stock_v) if stock_v is not None else (not bool(oos_v) if oos_v is not None else True)
        qty = _first(d, fm.qty)
        title = name.strip()
        if isinstance(qty, str) and qty.strip() and qty.strip().lower() not in title.lower():
            title = f"{title} {qty.strip()}"  # many APIs keep pack size in a separate field
        ext_id = _first(d, fm.id)
        listing = RawListing(
            platform=platform,
            title=title,
            price=round(price, 2),
            mrp=round(mrp, 2) if mrp and mrp >= price else None,
            in_stock=in_stock,
            external_id=str(ext_id) if ext_id is not None else None,
            image_url=_image(_first(d, fm.image)),
            url=fm.url_template.format(id=ext_id) if fm.url_template and ext_id else None,
        )
        key = listing.external_id or f"{title.lower()}|{price}"
        out.setdefault(key, listing)  # de-dupe: the same product often appears in several widgets
    return list(out.values())


def parse_html(html: str, platform: str, fm: FieldMap | None = None, card_selector: str | None = None) -> list[RawListing]:
    """Fallback for server-rendered pages: embedded JSON first, then CSS product cards."""
    soup = BeautifulSoup(html, "html.parser")
    found: list[RawListing] = []

    nd = soup.find("script", id="__NEXT_DATA__")
    if nd and nd.string:
        found += find_products(json.loads(nd.string), platform, fm)

    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "{}")
        except json.JSONDecodeError:
            continue
        for d in walk(data):
            if d.get("@type") == "Product":
                offers = d.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = _num(offers.get("price"))
                if d.get("name") and price:
                    found.append(
                        RawListing(
                            platform=platform,
                            title=d["name"],
                            price=price,
                            in_stock="OutOfStock" not in str(offers.get("availability", "")),
                            image_url=_image(d.get("image")),
                            url=d.get("url"),
                            external_id=d.get("sku"),
                        )
                    )

    if not found and card_selector:
        for card in soup.select(card_selector):
            name_el = card.select_one("[data-testid*=name], .product-name, h3, h4")
            price_el = card.select_one("[data-testid*=price], .price, [class*=Price]")
            price = _num(price_el.get_text()) if price_el else None
            if name_el and price:
                img = card.find("img")
                found.append(
                    RawListing(
                        platform=platform,
                        title=name_el.get_text(" ", strip=True),
                        price=price,
                        image_url=img.get("src") if img else None,
                        in_stock="out of stock" not in card.get_text(" ").lower(),
                    )
                )
    return found
