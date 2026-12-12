"""Shared building blocks for every collector.

Design rules (see docs/DATA_EXTRACTION.md):
* Politeness first: per-platform rate limiter with jitter, robots.txt check,
  identify honestly, cache, and stop on the first sign of blocking.
* We never solve CAPTCHAs or defeat bot protection. A 403/429/challenge page is
  treated as "this source is not permitted right now": the run for that
  platform is marked `blocked`, the last good prices stay in the DB (with their
  timestamp shown in the UI), and the platform is retried on the next schedule.
* Transient failures (timeouts, 5xx) are retried with exponential backoff.
"""
from __future__ import annotations

import logging
import random
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TypeVar
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

log = logging.getLogger("scraper")
T = TypeVar("T")

USER_AGENT = "QuickCompareBot/1.0 (+price-comparison research; contact: see README)"


@dataclass
class RawListing:
    """One product tile as seen on a platform, before matching."""

    platform: str
    title: str
    price: float
    mrp: float | None = None
    in_stock: bool = True
    external_id: str | None = None
    image_url: str | None = None
    url: str | None = None
    eta_minutes: int | None = None
    category: str | None = None
    query: str | None = None

    @property
    def discount_pct(self) -> float | None:
        if self.mrp and self.mrp > self.price:
            return round((self.mrp - self.price) / self.mrp * 100, 1)
        return None


@dataclass
class CollectResult:
    platform: str
    listings: list[RawListing] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    blocked: bool = False
    queries_done: int = 0

    @property
    def status(self) -> str:
        if self.blocked:
            return "blocked"
        if self.errors and not self.listings:
            return "failed"
        if self.errors:
            return "partial"
        return "success"


class ScrapeError(Exception):
    """Transient error - worth retrying."""


class BlockedError(Exception):
    """Bot protection / CAPTCHA / 403 - do NOT retry or try to bypass."""


class DisallowedError(Exception):
    """robots.txt or ToS disallows this path."""


class RateLimiter:
    """Minimum interval between requests (+ random jitter), thread-safe."""

    def __init__(self, min_interval_s: float, jitter_s: float = 1.0):
        self.min_interval = min_interval_s
        self.jitter = jitter_s
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            target = self._last + self.min_interval + random.uniform(0, self.jitter)
            delay = target - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


def with_retries(fn: Callable[[], T], *, attempts: int = 3, base_delay: float = 2.0, label: str = "") -> T:
    """Exponential backoff with full jitter. BlockedError/DisallowedError are never retried."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except (BlockedError, DisallowedError):
            raise
        except Exception as exc:  # noqa: BLE001 - we re-raise after the last attempt
            if attempt == attempts:
                raise
            delay = random.uniform(0, base_delay * 2 ** (attempt - 1))
            log.warning("%s attempt %d/%d failed (%s); retrying in %.1fs", label, attempt, attempts, exc, delay)
            time.sleep(delay)
    raise RuntimeError("unreachable")


@lru_cache(maxsize=32)
def _robots(origin: str) -> RobotFileParser | None:
    rp = RobotFileParser()
    try:
        resp = requests.get(f"{origin}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=10)
        if resp.status_code >= 400:
            return None  # no robots.txt -> no restrictions declared
        rp.parse(resp.text.splitlines())
        return rp
    except requests.RequestException:
        return None


def robots_allowed(url: str, user_agent: str = USER_AGENT) -> bool:
    p = urlparse(url)
    rp = _robots(f"{p.scheme}://{p.netloc}")
    return True if rp is None else rp.can_fetch(user_agent, url)


BLOCK_MARKERS = ("captcha", "cf-chl", "challenge-platform", "access denied", "are you a robot", "unusual traffic")


def looks_blocked(status: int, body: str | None = None) -> bool:
    if status in (401, 403, 429, 503) and body is not None:
        return True
    if body:
        low = body[:20000].lower()
        return any(m in low for m in BLOCK_MARKERS)
    return status in (403, 429)


class BaseCollector(ABC):
    """Subclasses implement `search(query)`; `collect()` adds the batch loop,
    error accounting and the stop-on-block circuit breaker."""

    slug: str = ""

    def __init__(self, *, pincode: str, lat: float, lon: float, min_delay_s: float = 3.0, max_retries: int = 3):
        self.pincode, self.lat, self.lon = pincode, lat, lon
        self.limiter = RateLimiter(min_delay_s)
        self.max_retries = max_retries

    @abstractmethod
    def search(self, query: str) -> list[RawListing]: ...

    def setup(self) -> None:  # noqa: B027 - optional hook, e.g. launch browser
        return None

    def teardown(self) -> None:  # noqa: B027 - optional hook
        return None

    def collect(self, queries: list[str]) -> CollectResult:
        result = CollectResult(platform=self.slug)
        try:
            self.setup()
            for q in queries:
                try:
                    items = with_retries(
                        lambda q=q: self.search(q), attempts=self.max_retries, label=f"{self.slug}:{q}"
                    )
                    for it in items:
                        it.query = q
                    result.listings.extend(items)
                    result.queries_done += 1
                except BlockedError as exc:
                    log.error("%s blocked on %r: %s - stopping this platform for this run", self.slug, q, exc)
                    result.blocked = True
                    result.errors.append(f"blocked: {exc}")
                    break  # circuit breaker: don't keep hammering a site that said no
                except DisallowedError as exc:
                    result.errors.append(f"disallowed: {exc}")
                    break
                except Exception as exc:  # noqa: BLE001
                    log.exception("%s failed on %r", self.slug, q)
                    result.errors.append(f"{q}: {exc}")
        finally:
            self.teardown()
        return result
