"""The price pipeline: collect -> normalise/match -> upsert latest -> history.

    collectors (one thread per platform, I/O bound)
        |  RawListing[]
        v
    Matcher (brand + pack-size blocking, fuzzy title score)
        |  catalog_product_id
        v
    product_prices  (UPSERT on catalog_product_id + platform_id + pincode)
    price_snapshots (append only when price/stock changed -> compact history)
    scrape_runs     (one row per platform per run: status, counts, error)

If a platform is blocked/failing, its previous prices are left untouched and
the UI shows their (older) last-updated timestamp - stale data is labelled,
never silently presented as fresh.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import CatalogProduct, Platform, PriceSnapshot, ProductPrice, ScrapeRun

from .base import BaseCollector, CollectResult, RawListing
from .matching import Matcher, display_name, parse_title
from .platforms import LIVE_COLLECTORS, PLATFORMS

log = logging.getLogger("scraper.pipeline")


def ensure_platforms(db: Session) -> dict[str, Platform]:
    existing = {p.slug: p for p in db.scalars(select(Platform))}
    for spec in PLATFORMS:
        if spec["slug"] not in existing:
            p = Platform(**spec)
            db.add(p)
            existing[p.slug] = p
    db.commit()
    return existing


def build_collectors(mode: str, jitter: bool) -> tuple[list[BaseCollector], list[str]]:
    s = get_settings()
    kw = dict(pincode=s.scraper_pincode, lat=s.scraper_lat, lon=s.scraper_lon)
    if mode == "mock":
        from .mock import mock_collectors

        return mock_collectors(jitter=jitter, **kw), [""]  # "" = whole fixture
    from .http_api import partner_collectors_from_env

    queries = [q.strip() for q in s.scraper_queries.split(",") if q.strip()]
    live: list[BaseCollector] = [
        cls(min_delay_s=s.scraper_min_delay_s, max_retries=s.scraper_max_retries, **kw)
        for cls in LIVE_COLLECTORS.values()
    ]
    return live + partner_collectors_from_env(**kw), queries


class Upserter:
    def __init__(self, db: Session, pincode: str, threshold: int):
        self.db, self.pincode = db, pincode
        self.matcher = Matcher(threshold)
        for cp in db.scalars(select(CatalogProduct)):
            self.matcher.add(cp.id, parse_title(cp.name + (f" {cp.quantity_label}" if cp.quantity_label else "")))
        self._seen: set[tuple[int, int]] = set()

    def catalog_for(self, listing: RawListing) -> tuple[CatalogProduct, float]:
        parsed = parse_title(listing.title)
        cid, score = self.matcher.match(parsed)
        if cid is not None:
            cp = self.db.get(CatalogProduct, cid)
            if not cp.image_url and listing.image_url:
                cp.image_url = listing.image_url
            return cp, score
        cp = CatalogProduct(
            name=display_name(parsed),
            brand=parsed.brand.title() if parsed.brand else None,
            quantity_label=parsed.qty_label,
            quantity_value=parsed.qty_value,
            quantity_unit=parsed.qty_unit,
            category=listing.category,
            image_url=listing.image_url,
            match_key=parsed.match_key,
        )
        self.db.add(cp)
        self.db.flush()
        self.matcher.add(cp.id, parsed)
        return cp, 100.0

    def upsert(self, platform: Platform, listing: RawListing, now: datetime) -> bool:
        cp, score = self.catalog_for(listing)
        key = (cp.id, platform.id)
        if key in self._seen:  # same SKU surfaced by two queries in one run
            return False
        self._seen.add(key)

        pp = self.db.scalar(
            select(ProductPrice).where(
                ProductPrice.catalog_product_id == cp.id,
                ProductPrice.platform_id == platform.id,
                ProductPrice.pincode == self.pincode,
            )
        )
        changed = pp is None or float(pp.price) != listing.price or pp.in_stock != listing.in_stock
        if pp is None:
            pp = ProductPrice(catalog_product_id=cp.id, platform_id=platform.id, pincode=self.pincode)
            self.db.add(pp)
        pp.external_id = listing.external_id
        pp.external_title = listing.title[:300]
        pp.url = listing.url
        pp.price = listing.price
        pp.mrp = listing.mrp
        pp.discount_pct = listing.discount_pct
        pp.in_stock = listing.in_stock
        pp.delivery_eta_minutes = listing.eta_minutes
        pp.match_score = score
        pp.scraped_at = now
        if changed:
            self.db.add(
                PriceSnapshot(
                    catalog_product_id=cp.id,
                    platform_id=platform.id,
                    pincode=self.pincode,
                    price=listing.price,
                    in_stock=listing.in_stock,
                    scraped_at=now,
                )
            )
        return True


def run_pipeline(db: Session, mode: str | None = None, jitter: bool = True) -> list[dict]:
    s = get_settings()
    mode = mode or s.scraper_mode
    platforms = ensure_platforms(db)
    collectors, queries = build_collectors(mode, jitter)

    runs: dict[str, ScrapeRun] = {}
    for c in collectors:
        if c.slug not in platforms:
            continue
        runs[c.slug] = ScrapeRun(platform_id=platforms[c.slug].id, mode=mode, query_count=len(queries))
        db.add(runs[c.slug])
    db.commit()

    # Network-bound collection runs in parallel (one worker per platform); DB writes stay on this thread.
    with ThreadPoolExecutor(max_workers=max(1, len(collectors))) as pool:
        results: list[CollectResult] = list(pool.map(lambda c: c.collect(queries), collectors))

    upserter = Upserter(db, s.scraper_pincode, s.match_threshold)
    summary = []
    for res in results:
        platform = platforms.get(res.platform)
        if platform is None:
            continue
        now = datetime.now(UTC)
        matched = sum(upserter.upsert(platform, listing, now) for listing in res.listings)
        run = runs[res.platform]
        run.status, run.items_found, run.items_matched = res.status, len(res.listings), matched
        run.error = "; ".join(res.errors)[:2000] or None
        run.finished_at = datetime.now(UTC)
        db.commit()
        summary.append({"platform": res.platform, "status": res.status, "found": len(res.listings), "upserted": matched})
        log.info("pipeline %s: %s", res.platform, summary[-1])
    return summary


def run_pipeline_sync(mode: str | None = None) -> list[dict]:
    """Entry point for background tasks / the scheduler (owns its DB session)."""
    with SessionLocal() as db:
        return run_pipeline(db, mode)
