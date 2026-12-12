"""Offline collector backed by a JSON fixture. Lets the whole pipeline (match ->
upsert -> history -> API -> UI) run deterministically in demos and CI, and
optionally simulates minute-by-minute price movement with `jitter=True`."""
from __future__ import annotations

import json
import random
from pathlib import Path

from .base import BaseCollector, RawListing
from .platforms import PLATFORMS

FIXTURE = Path(__file__).parent / "data" / "mock_listings.json"


class MockCollector(BaseCollector):
    def __init__(self, slug: str, *, jitter: bool = False, **kw):
        super().__init__(min_delay_s=0, **kw)
        self.slug = slug
        self.jitter = jitter
        self._data = json.loads(FIXTURE.read_text())[slug]

    def search(self, query: str) -> list[RawListing]:
        tokens = query.lower().split()
        out = []
        for row in self._data:
            if tokens and not all(t in row["title"].lower() for t in tokens):
                continue
            price, in_stock = float(row["price"]), row.get("in_stock", True)
            if self.jitter:
                if random.random() < 0.25:
                    price = max(1.0, price + random.choice([-2, -1, 1, 2]))
                if random.random() < 0.05:
                    in_stock = not in_stock
            out.append(
                RawListing(
                    platform=self.slug,
                    external_id=row["id"],
                    title=row["title"],
                    price=price,
                    mrp=float(row["mrp"]) if row.get("mrp") else None,
                    in_stock=in_stock,
                    eta_minutes=row.get("eta"),
                    category=row.get("category"),
                    image_url=row.get("image"),
                    url=None,
                )
            )
        return out


def mock_collectors(jitter: bool, **kw) -> list[MockCollector]:
    return [MockCollector(p["slug"], jitter=jitter, **kw) for p in PLATFORMS]
