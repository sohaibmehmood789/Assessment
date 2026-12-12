"""Playwright collector: load the platform's public search page like a normal
browser session (with a delivery location set) and capture the JSON the app
itself fetches. Used only where browser automation is permitted.

Why network interception instead of DOM scraping?
* The SPA renders from JSON; the JSON has clean fields (ids, mrp, stock flag,
  ETA) while the DOM has obfuscated CSS class names that change every deploy.
* Pagination is infinite scroll: scrolling triggers the next-page XHR, which we
  capture the same way.
"""
from __future__ import annotations

import json
import logging
import re
from urllib.parse import quote_plus

from .base import BaseCollector, BlockedError, DisallowedError, RawListing, ScrapeError, looks_blocked, robots_allowed
from .extract import FieldMap, find_products, parse_html

log = logging.getLogger("scraper.browser")


class PlaywrightCollector(BaseCollector):
    search_url: str = ""  # with {q}
    api_pattern: re.Pattern = re.compile(r"search", re.I)  # which XHR URLs carry product JSON
    field_map: FieldMap = FieldMap()
    card_selector: str | None = None  # DOM fallback
    max_scrolls: int = 3  # pagination depth
    respect_robots: bool = True
    headless: bool = True

    def setup(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # optional dependency
            raise ScrapeError("playwright not installed: pip install -r requirements-scraper.txt") from exc
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._ctx = self._browser.new_context(
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            geolocation={"latitude": self.lat, "longitude": self.lon},
            permissions=["geolocation"],
            viewport={"width": 1366, "height": 900},
        )
        # Block heavy assets we don't need: faster and lighter on the platform's CDN.
        self._ctx.route(re.compile(r"\.(png|jpe?g|webp|gif|svg|woff2?|mp4)(\?|$)"), lambda r: r.abort())

    def teardown(self) -> None:
        for attr in ("_ctx", "_browser"):
            obj = getattr(self, attr, None)
            if obj:
                obj.close()
        if getattr(self, "_pw", None):
            self._pw.stop()

    def prepare_location(self, page) -> None:
        """Hook: platforms gate prices behind a delivery location (pincode/lat-lon)."""

    def search(self, query: str) -> list[RawListing]:
        url = self.search_url.format(q=quote_plus(query))
        if self.respect_robots and not robots_allowed(url):
            raise DisallowedError(f"robots.txt disallows {url}")

        self.limiter.wait()
        captured: list[object] = []
        page = self._ctx.new_page()

        def on_response(resp):
            try:
                if self.api_pattern.search(resp.url) and "json" in (resp.headers.get("content-type") or ""):
                    captured.append(resp.json())
            except Exception:  # noqa: BLE001 - body may be unavailable for redirects
                pass

        page.on("response", on_response)
        try:
            self.prepare_location(page)
            resp = page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            html = page.content()
            if resp is None or looks_blocked(resp.status, html):
                raise BlockedError(f"HTTP {resp.status if resp else '?'} / challenge page on {url}")
            if resp.status >= 500:
                raise ScrapeError(f"HTTP {resp.status}")
            page.wait_for_load_state("networkidle", timeout=15_000)

            for _ in range(self.max_scrolls):  # infinite-scroll pagination
                before = len(captured)
                page.mouse.wheel(0, 4000)
                page.wait_for_timeout(1200)
                if len(captured) == before:
                    break

            listings: list[RawListing] = []
            for payload in captured:
                listings += find_products(payload, self.slug, self.field_map)
            if not listings:  # fallback: embedded JSON / DOM cards
                listings = parse_html(page.content(), self.slug, self.field_map, self.card_selector)
            log.info("%s %r -> %d listings (%d json payloads)", self.slug, query, len(listings), len(captured))
            return listings
        finally:
            page.close()


def dump_payloads_for_debugging(payloads: list[object], path: str) -> None:
    """Save captured JSON so field mappings can be inspected offline."""
    with open(path, "w") as f:
        json.dump(payloads, f, indent=2, default=str)
