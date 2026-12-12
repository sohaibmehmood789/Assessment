# Technical explanation: 10-minute walkthrough + Q&A prep (Task 5)

## Suggested 10-minute script

**0:00–1:00 · What it is.** "Two products in one codebase. One is a price comparator for quick commerce: Blinkit, Zepto, Instamart and BigBasket. The other is a multi-vendor marketplace with customer, vendor and admin roles. FastAPI and SQLAlchemy on Postgres/Supabase, a Next.js frontend, and a separate scraper worker."

**1:00–3:30 · Price comparison demo** (`/compare`)
* Search "milk". Two products come back, and *Amul Taaza* and *Amul Gold* are **not** merged even though both are Amul 500 ml.
* Point at the lowest-price highlight, discount %, out-of-stock row (never "lowest"), ETA, and "updated X ago".
* Filter by platform and in-stock, and sort by savings or fastest delivery.
* Add both to the basket: totals per platform, missing items, and the cheapest-if-split total.

**3:30–5:30 · How the data gets there** (open `scraper/`)
* `pipeline.py`: collectors run in parallel → matcher → upsert the latest price → write history only on change → a `scrape_runs` audit row.
* `browser.py`: Playwright opens the search page with geolocation set and **captures the JSON the SPA fetches**. That's more stable than DOM class names. Scrolling handles pagination.
* `base.py`: rate limiter, retry with backoff, robots.txt check, and stop on block. "I deliberately don't bypass CAPTCHAs or Cloudflare. For production I'd use partner feeds."
* `matching.py`: brand + pack-size blocking, then a rapidfuzz score. Show the tests.

**5:30–8:00 · Marketplace demo**
* Customer: add a FreshMart item and a Daily Needs item → the cart shows 2 shipments → checkout.
* Vendor (`freshmart@demo.com`): the order shows subtotal, 10 % commission and payout. Mark it packed → shipped → delivered.
* Admin: approve the pending vendor → Commissions & payouts → Run settlement → net payout = gross − commission → mark paid with a UTR.

**8:00–10:00 · Backend design** (open `models.py`, `services/orders.py`)
* The ERD (docs/ARCHITECTURE.md): `orders` → `vendor_orders` → `order_items`, plus the `commissions` ledger and `settlements`.
* Checkout transaction: row locks with `FOR UPDATE`, validation, split, commission snapshot, stock decrement, payment.
* RBAC: the `require_roles` dependency, plus ownership checks in queries that return 404.

## Likely questions and answers

**Why separate `orders` and `vendor_orders`?**
The customer pays once, but each vendor fulfils, ships, gets paid and can cancel independently. The commission and payout belong to each vendor's slice. Without the split, one vendor's cancellation would block everyone else.

**How do you stop two customers buying the last item?**
Checkout runs in a single transaction. On Postgres, `SELECT … FOR UPDATE` locks the inventory rows in ascending id order, which avoids deadlocks. The second checkout waits, re-reads quantity 0 and gets a 409. There's also a `CHECK (quantity >= 0)` as a last line of defence.

**Why store `product_name` and `unit_price` on order items?**
They're invoice history. If a vendor renames a product, changes its price or deletes it, past orders must not change. `product_id` is `SET NULL` on delete for the same reason.

**When is commission "earned"?**
It's accrued at checkout and reversed on cancellation. Settlement only includes vendor orders that are **delivered**, so returns or cancellations can't claw back money already paid. Settling marks rows `settled` with a `settlement_id`, so a rerun is idempotent (there's a test for this).

**How would you do real payment splitting?**
Use Razorpay Route or Cashfree Split. Create linked accounts per vendor at onboarding (KYC), then at capture create transfers of `vendor_payout` per vendor order with an on-hold period until delivery. The settlement table becomes the reconciliation record, with the UTR stored in `reference`.

**Why float vs Decimal?**
Money is `NUMERIC(12,2)` in the DB and `Decimal` in Python, rounded half-up to the paisa in one helper. Floats produce off-by-a-paisa errors in commission totals.

**How does auth work?**
Passwords are hashed with PBKDF2-SHA256 at 310k iterations, salted, and compared in constant time. Login returns a JWT with `sub` and `role`, valid 24 h. FastAPI dependencies decode it on each request and load the user, so a deactivated user loses access immediately. Role checks happen on the server; the UI guard is only for UX.

**Why does Blinkit's price depend on location?**
Each pincode is served by a different dark store with its own stock and pricing. The collector sets geolocation, and prices are stored per pincode.

**What happens when a platform blocks you?**
`BlockedError` is raised, the platform is skipped for the run, and the run is marked `blocked`. The old prices remain, with their real timestamp shown. The next scheduled run tries again at normal volume. There's no CAPTCHA solving or proxy rotation; that's a terms-of-service and legal line.

**Product matching false positives?**
Blocking on brand + normalised pack size removes most of them. Then a token-set fuzzy score ≥ 82 is required. The score is stored per row so low-confidence matches can be audited. Next steps: barcodes when available, a manual override table, and embeddings.

**How would you scale the scraper?**
One queue per platform with concurrency 1 (to respect the rate limit), workers on a job queue, prioritised refresh (popular SKUs more often), and Redis caching of search responses for about 60 s.

**Why FastAPI and SQLAlchemy?**
Type-driven validation and OpenAPI docs for free, Pydantic schemas double as documentation, and SQLAlchemy 2.0 gives portable SQL that runs on Supabase Postgres in production and SQLite in tests.

**What would you do next?**
* Alembic migrations.
* Refresh tokens in httpOnly cookies.
* Image upload to Supabase Storage.
* Price-drop alerts from `price_snapshots`.
* A React Native or Expo app reusing the same API.
* Postgres full-text or trigram search.
