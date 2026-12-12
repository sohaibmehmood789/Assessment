"""Platform registry and platform-specific collector configuration.

NOTE: internal endpoints and JSON field names of Blinkit/Zepto are not public
and change without notice. The patterns below are starting points to verify in
Chrome DevTools -> Network (filter: Fetch/XHR, search a product, inspect the
response). Because extraction is alias-based (see extract.FieldMap), adapting
to a change is usually a one-line edit here, not a rewrite.
"""
from __future__ import annotations

import re

from .browser import PlaywrightCollector
from .extract import FieldMap

PLATFORMS = [
    {"slug": "blinkit", "name": "Blinkit", "base_url": "https://blinkit.com", "color": "#F8CB46"},
    {"slug": "zepto", "name": "Zepto", "base_url": "https://www.zeptonow.com", "color": "#7B2CBF"},
    {"slug": "instamart", "name": "Swiggy Instamart", "base_url": "https://www.swiggy.com/instamart", "color": "#FC8019"},
    {"slug": "bigbasket", "name": "BigBasket (BB Now)", "base_url": "https://www.bigbasket.com", "color": "#84C225"},
]


class BlinkitCollector(PlaywrightCollector):
    slug = "blinkit"
    search_url = "https://blinkit.com/s/?q={q}"
    api_pattern = re.compile(r"/v\d+/(layout/)?search", re.I)
    field_map = FieldMap(url_template="https://blinkit.com/prn/x/prid/{id}")
    card_selector = "[data-testid='plp-product'], div[role='button'][id]"

    def prepare_location(self, page) -> None:
        # Blinkit reads the delivery location from the browser geolocation granted
        # in the context; prices/stock are store-specific, so location matters.
        page.goto("https://blinkit.com/", wait_until="domcontentloaded", timeout=30_000)


class ZeptoCollector(PlaywrightCollector):
    slug = "zepto"
    search_url = "https://www.zeptonow.com/search?query={q}"
    api_pattern = re.compile(r"(api|bff).*search", re.I)
    # Zepto's API has historically returned prices in paise (e.g. 3200 = Rs 32).
    field_map = FieldMap(price_divisor=100.0, url_template="https://www.zeptonow.com/pn/x/pvid/{id}")
    card_selector = "a[data-testid='product-card'], [data-testid='product-card']"


LIVE_COLLECTORS = {c.slug: c for c in (BlinkitCollector, ZeptoCollector)}
