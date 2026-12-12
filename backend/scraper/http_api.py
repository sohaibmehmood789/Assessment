"""`requests`-based collector for JSON APIs we are permitted to use (partner /
affiliate feeds, or open data). Demonstrates sessions, timeouts, pagination,
rate limiting, Retry-After handling and JSON parsing.

Two concrete uses:
* PartnerFeedCollector  - generic "GET {base}/search?q=...&page=N" style feed
                          (configure with env vars when a platform/aggregator
                          grants API access - the preferred, ToS-safe source).
* enrich_from_open_food_facts - fills in missing brand/images for catalogue
                          products from the Open Food Facts public API.
"""
from __future__ import annotations

import logging
import os
import time

import requests

from .base import USER_AGENT, BaseCollector, BlockedError, RateLimiter, RawListing, ScrapeError, looks_blocked
from .extract import FieldMap, find_products

log = logging.getLogger("scraper.http")


class JsonApiClient:
    def __init__(self, base_url: str, *, headers: dict | None = None, min_delay_s: float = 1.0, timeout: float = 15):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
        self.limiter = RateLimiter(min_delay_s, jitter_s=0.5)
        self.timeout = timeout

    def get(self, path: str, params: dict | None = None) -> dict:
        self.limiter.wait()
        try:
            resp = self.session.get(f"{self.base_url}{path}", params=params, timeout=self.timeout)
        except (requests.Timeout, requests.ConnectionError) as exc:
            raise ScrapeError(str(exc)) from exc
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "5"))
            if retry_after > 60:
                raise BlockedError(f"rate limited for {retry_after}s")
            time.sleep(retry_after)
            raise ScrapeError("429 Too Many Requests")  # caller's with_retries() tries again
        if resp.status_code >= 500:
            raise ScrapeError(f"HTTP {resp.status_code}")
        ctype = resp.headers.get("content-type", "")
        if resp.status_code in (401, 403) or ("html" in ctype and looks_blocked(resp.status_code, resp.text)):
            raise BlockedError(f"HTTP {resp.status_code}")
        resp.raise_for_status()
        return resp.json()


class PartnerFeedCollector(BaseCollector):
    """Paginates `GET {PARTNER_FEED_URL}/search?q=&page=&pincode=` until an empty page."""

    max_pages = 5

    def __init__(self, slug: str, base_url: str, api_key: str | None = None, field_map: FieldMap | None = None, **kw):
        super().__init__(**kw)
        self.slug = slug
        self.client = JsonApiClient(base_url, headers={"Authorization": f"Bearer {api_key}"} if api_key else None)
        self.field_map = field_map or FieldMap()

    def search(self, query: str) -> list[RawListing]:
        out: list[RawListing] = []
        for page in range(1, self.max_pages + 1):
            data = self.client.get("/search", {"q": query, "page": page, "pincode": self.pincode})
            items = find_products(data, self.slug, self.field_map)
            if not items:
                break
            out += items
            if not data.get("has_more", data.get("next")):
                break
        return out


def partner_collectors_from_env(**kw) -> list[PartnerFeedCollector]:
    """PARTNER_FEEDS="instamart=https://feed.example.com/v1|KEY,bigbasket=https://..."."""
    spec = os.getenv("PARTNER_FEEDS", "").strip()
    out = []
    for part in filter(None, (p.strip() for p in spec.split(","))):
        slug, _, rest = part.partition("=")
        url, _, key = rest.partition("|")
        out.append(PartnerFeedCollector(slug.strip(), url.strip(), key.strip() or None, **kw))
    return out


def enrich_from_open_food_facts(name: str, brand: str | None = None) -> dict | None:
    """Best-effort brand/image lookup. Open Food Facts is open data (ODbL)."""
    client = JsonApiClient("https://world.openfoodfacts.org", min_delay_s=1.0)
    try:
        data = client.get(
            "/cgi/search.pl",
            {"search_terms": f"{brand or ''} {name}".strip(), "json": 1, "page_size": 5, "countries_tags_en": "india"},
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("OFF lookup failed for %r: %s", name, exc)
        return None
    for p in data.get("products", []):
        if p.get("image_front_small_url"):
            return {"image_url": p["image_front_small_url"], "brand": (p.get("brands") or "").split(",")[0] or None}
    return None
