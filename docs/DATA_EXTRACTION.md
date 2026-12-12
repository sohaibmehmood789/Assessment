# Data extraction: how prices are collected from Blinkit, Zepto and others

## 1. Ground rules

Blinkit and Zepto publish no public product API. Their web apps sit behind bot protection (Cloudflare-style challenges, fingerprinting, CAPTCHAs). This system's position is:

* **We do not bypass access controls.** That rules out CAPTCHA solving, challenge or fingerprint spoofing, rotating residential proxies to dodge bans, and reuse of private or mobile-app API keys. All of these breach the platforms' terms and can create legal exposure. A collector that gets challenged stops, logs `blocked` in `scrape_runs`, and leaves the last good prices in place. The UI shows their true *last updated* time.
* **Sources in order of preference:**
  1. **Partner, affiliate or data-licensing feeds.** These are ToS-safe and stable. Plug them in via `PARTNER_FEEDS` ([`http_api.py`](../backend/scraper/http_api.py), `PartnerFeedCollector`).
  2. **Public pages fetched in a normal browser session, where robots.txt and the ToS allow it.** This is the Playwright collector, at human-like volume: a few queries per platform per refresh, ≥3 s apart.
  3. **Open data for enrichment.** For example, Open Food Facts supplies brand and images (`enrich_from_open_food_facts`).
  4. **Mock fixture** for development, demos and CI.

## 2. How to discover where the data lives (Chrome DevTools)

1. Open the platform, set a delivery location, then open DevTools → **Network** → filter **Fetch/XHR**.
2. Search "amul milk". Look for the request whose **Response** holds product objects (name, price, mrp, inventory, image). On these SPAs it's a JSON search/layout endpoint, not the HTML document.
3. Note the following:
   * **URL pattern.** This goes into `api_pattern` in [`platforms.py`](../backend/scraper/platforms.py).
   * **Field names.** For example `name`, `price` / `sellingPrice`, `mrp`, `inventory` / `outOfStock`, `image_url`. They go into a `FieldMap` alias list.
   * **Units.** Some APIs send **paise** (3200 = ₹32), which is why `FieldMap.price_divisor` exists.
   * **Location dependence.** Prices, stock and ETA change with lat/lon or store id. That's why `product_prices` is keyed by pincode.
   * **Pagination.** This shows up as `page`/`offset` params, a `next_url` or cursor in the JSON, or infinite scroll.
4. Save a sample response. `browser.dump_payloads_for_debugging()` writes the captured payloads to disk so you can build and test field mappings offline (see `tests/test_matching.py::test_find_products_walks_nested_json_and_handles_paise`).

## 3. Collection techniques implemented

| Technique | Where | Used for |
|---|---|---|
| **Playwright** (headless Chromium) | `scraper/browser.py` → `PlaywrightCollector` | SPAs that render client-side. It sets geolocation, opens the search URL and **captures the JSON responses** the app itself fetches (`page.on("response")`). It scrolls to trigger the next page, and blocks images and fonts to reduce load. |
| **requests + JSON APIs** | `scraper/http_api.py` → `JsonApiClient`, `PartnerFeedCollector` | Permitted APIs and feeds: a `Session` with timeouts, page loops until an empty page or `has_more=false`, 429 handling with `Retry-After`, and 5xx retries. |
| **BeautifulSoup** | `scraper/extract.py` → `parse_html` | Server-rendered pages. It reads `__NEXT_DATA__` and JSON-LD `Product` blocks first (structured data), then falls back to CSS product cards. |
| **JSON parsing** | `scraper/extract.py` → `find_products` | It walks **any** JSON tree and picks out dicts that look like products: a name-like key plus a price-like key. Aliases are configurable, which makes it robust to deep, changing layouts (`widgets[3].items[*].product…`). It de-duplicates by external id. |

Why intercept network JSON instead of scraping the DOM? Quick-commerce DOMs use generated CSS class names that change on every deploy. The JSON has stable keys plus fields the DOM hides: ids, MRP, stock flags and ETA.

## 4. Reliability: rate limits, errors, retries

All of this lives in `scraper/base.py`:

* **`RateLimiter`.** A per-platform minimum interval (`SCRAPER_MIN_DELAY_S`, default 3 s) plus random jitter, thread-safe.
* **`with_retries`.** Exponential backoff with full jitter for *transient* errors (timeouts, 5xx, 429). The default is 3 attempts.
* **`BlockedError`.** Raised on 401/403/429 with a long `Retry-After`, or on challenge or CAPTCHA markers. It is **never retried**. A circuit breaker stops the platform for the rest of the run.
* **`DisallowedError`.** Raised when robots.txt disallows the URL. The platform is skipped.
* **Partial success.** The run is recorded as `success`, `partial`, `blocked` or `failed` per platform in `scrape_runs`, which you can see under Admin → Price pipeline. One platform failing never blocks the others.
* **Isolation.** Platforms are collected in parallel (one thread each). DB writes happen on one thread after collection finishes.

## 5. Scheduled refresh

* **Worker:** `python -m scraper.scheduler` runs APScheduler with an interval of `REFRESH_INTERVAL_MINUTES` (default 30). It uses `max_instances=1` and `coalesce=True` so runs never overlap, and adds ±60 s jitter so requests don't land on the exact minute every time.
* **Serverless alternative:** `python -m scraper.scheduler --once` from a cron. A [GitHub Actions schedule](../.github/workflows/price-refresh.yml) and a Render cron job are both provided.
* **On demand:** Admin → "Run price refresh now" (`POST /api/admin/scrape/refresh`) runs the pipeline as a FastAPI background task.
* **Freshness strategy at scale:** refresh popular SKUs more often than the long tail, and refresh on demand when a user searches something stale (older than N minutes).

## 6. Product matching across platforms

The same SKU has different titles on each app:

| Blinkit | Zepto | Instamart |
|---|---|---|
| Amul Taaza Toned Milk (500 ml) | Amul Taaza Toned Fresh Milk 500ml Pouch | Amul Taaza Toned Milk 500 ml |
| Aashirvaad Shudh Chakki Atta (5 kg) | Aashirvaad Shudh Chakki Whole Wheat Atta 5 Kg | Aashirvaad Atta - Shudh Chakki, 5 kg |

The algorithm lives in [`matching.py`](../backend/scraper/matching.py):

1. **Normalise.** Lowercase, strip accents and punctuation, unify spellings (`iodised→iodized`, `ltr→l`, `coca-cola→coca cola`), split `500ml → 500 ml`, and drop noise words (pouch, pack, fresh…).
2. **Extract attributes.**
   * **Brand:** a dictionary match, longest first, so `tata sampann` wins over `tata`. The fallback is the first word.
   * **Pack size:** a regex converted to base units, so `5 kg → 5000 g`, `1 L → 1000 ml` and `4 x 70 g → 280 g`.
3. **Blocking.** Only compare candidates with the **same brand and the same pack size (±2 %)**. This removes almost all false positives. *Amul Taaza 500 ml* is never compared with *Amul Taaza 1 L*.
4. **Fuzzy score.** Inside a block, compare the remaining words with rapidfuzz `token_set_ratio`, which ignores word order and extra words. Accept at ≥ `MATCH_THRESHOLD` (82).
5. Otherwise **create a new canonical `catalog_product`**. The score is stored on every price row (`match_score`), so low-confidence matches can be reviewed.

The tests prove both directions. Same products match. Different variants (Taaza vs Gold), sizes (1 kg vs 500 g), multipacks (70 g vs 4×70 g) and brands do not.

**Next steps with real data:**
* Use EAN/GTIN barcodes when a platform exposes them (an exact match).
* Add a small manual override table for hard cases.
* Add text embeddings for semantic matches like "curd" vs "dahi".

## 7. Delivery time is part of the price

Each offer stores `delivery_eta_minutes`. The UI shows it per platform and offers **"Fastest delivery"** sorting. When prices tie, the lowest-price pick prefers the faster ETA. Basket comparison shows the slowest ETA for each platform.

## 8. Data quality safeguards

* Prices ≤ 0 or non-numeric values are dropped. An MRP lower than the price is ignored.
* Out-of-stock offers are shown but can **never** be marked "Lowest".
* Every price row carries `scraped_at`, and stale data is labelled ("Updated 2 h ago"), never presented as live.
* History rows are only written on change, which makes price-drop alerts cheap to add later.
