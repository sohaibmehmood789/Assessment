# Architecture & database design

## System overview

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js app<br/>compare · shop · vendor · admin]
  end
  subgraph API[FastAPI]
    R[Routers<br/>auth · catalog · orders · vendor · admin · compare]
    S[Services<br/>checkout & splitting · settlement]
    D[Deps<br/>JWT + require_roles]
  end
  subgraph Worker[Price pipeline worker]
    C[Collectors<br/>Playwright · requests · BS4 · mock]
    M[Matcher]
    P[Pipeline upsert]
  end
  DB[(PostgreSQL / Supabase)]
  UI -- REST + Bearer JWT --> R
  R --> D
  R --> S --> DB
  R --> DB
  C --> M --> P --> DB
  Sched[APScheduler / cron] --> C
```

The API and the scraper share the same models and database, but they run as **separate processes**. A slow browser session can never block a customer's checkout, and each side can scale on its own.

## Entity-relationship diagram

```mermaid
erDiagram
  users ||--o| vendors : "owns (role=vendor)"
  users ||--o{ orders : places
  vendors ||--o{ products : sells
  categories ||--o{ products : groups
  categories ||--o{ categories : "parent"
  products ||--|| inventory : "stock"
  orders ||--|{ vendor_orders : "split into"
  vendors ||--o{ vendor_orders : fulfils
  orders ||--|{ order_items : contains
  vendor_orders ||--|{ order_items : contains
  products |o--o{ order_items : "snapshot of"
  orders ||--o{ payments : "paid by"
  vendor_orders ||--|| commissions : "earns"
  settlements ||--o{ commissions : "pays out"
  vendors ||--o{ settlements : receives

  platforms ||--o{ product_prices : lists
  catalog_products ||--o{ product_prices : "priced on"
  catalog_products ||--o{ price_snapshots : history
  platforms ||--o{ scrape_runs : audited
```

## Tables

### Marketplace

| Table | Purpose | Key columns / constraints |
|---|---|---|
| `users` | Every account | `email` unique, `password_hash` (PBKDF2), `role` ∈ customer/vendor/admin |
| `vendors` | Seller profile, 1:1 with a vendor user | `status` ∈ pending/approved/rejected/suspended, `commission_rate` (0–1, CHECK), `slug` unique |
| `categories` | Product taxonomy | self-referencing `parent_id` for sub-categories |
| `products` | Vendor's listing | `price > 0` CHECK, `mrp`, `is_active`, FK vendor (CASCADE), FK category (SET NULL) |
| `inventory` | Stock per product (1:1) | `quantity >= 0` CHECK, `low_stock_threshold` |
| `orders` | What the customer sees: one checkout | totals, shipping snapshot, derived `status` |
| `vendor_orders` | **Order splitting**: one row per vendor per order | own `status`, `subtotal`, snapshotted `commission_rate`, `commission_amount`, `vendor_payout` |
| `order_items` | Lines | `product_name` + `unit_price` **snapshots**, `product_id` SET NULL on delete |
| `payments` | Gateway transactions | `method`, `status`, `provider_ref`, `refunded_amount` |
| `commissions` | Fee ledger, one per vendor order | `status` ∈ accrued/settled/reversed, `settlement_id` |
| `settlements` | Vendor payout batches | gross, commission, net, `reference` (UTR), `paid_at` |

### Price comparison

| Table | Purpose | Key columns / constraints |
|---|---|---|
| `platforms` | Blinkit, Zepto, Instamart, BigBasket | `slug`, brand `color`, `is_active` |
| `catalog_products` | **Canonical** product that listings from every platform are matched onto | `brand`, `quantity_value` + `quantity_unit` (normalised g/ml/pc), `match_key` unique |
| `product_prices` | **Latest** offer per product × platform × pincode | UNIQUE(product, platform, pincode); price, mrp, discount, in_stock, delivery ETA, `match_score`, `scraped_at` |
| `price_snapshots` | Append-only history, written only when price or stock **changes** | index (product, time) |
| `scrape_runs` | One row per platform per run: status (success/partial/blocked/failed), counts, error | observability |

## Design decisions worth explaining

1. **Money is `NUMERIC(12,2)` and Python `Decimal`.** It is never stored as a float, because 0.1 + 0.2 ≠ 0.3. Rounding is half-up to the paisa in one helper, `money()`.
2. **Snapshots protect history.** Order items copy the name and price. Vendor orders copy the commission rate. Later edits to products or rates never rewrite past invoices or payouts.
3. **Order splitting.** One `Order` (customer view) has N `VendorOrder`s (fulfilment view). Each vendor sees and updates only its own slice. The parent status is derived: all the same → that status, a mix of delivered and cancelled → delivered, anything else → `processing`.
4. **Order state machine.** pending → confirmed → packed → shipped → delivered. Cancellation is allowed until shipped. Illegal jumps return 422. Cancelling restocks inventory, reverses the commission and refunds the vendor's share, which can leave a `partially_refunded` payment.
5. **No overselling.** Checkout runs in one transaction and takes `SELECT … FOR UPDATE` row locks on the inventory rows on Postgres. The locks are taken in ascending product order to avoid deadlocks. Stock is then validated and decremented.
6. **Commission and settlement.** A commission is *accrued* at checkout. It becomes *settleable* only once its vendor order is **delivered**, so there's no cancellation risk left. A settlement batches the eligible rows per vendor (net = gross − commission) and links them so nothing is ever paid twice. Production would make the payout through Razorpay Route or Cashfree Payouts and store the UTR in `reference`.
7. **Latest + history split for prices.** The compare page reads one small, unique-indexed row per product × platform (`product_prices`). History only grows when something changes, which keeps storage flat even with refreshes every few minutes.
8. **Pincode in the key.** Quick-commerce prices, stock and ETA depend on the dark store that serves your location, so the price row is keyed by pincode.
9. **Enums as VARCHAR + CHECK.** These are portable across Postgres and SQLite, and adding a value is a simple migration, unlike `ALTER TYPE`.
10. **Supabase specifics.** psycopg prepared statements are disabled for the transaction pooler. `schema.sql` enables RLS with no policies, so the public PostgREST endpoint can't read the tables. All access goes through the API, which enforces auth.

## API design

* REST, JSON, resource-oriented URLs, grouped by audience: public `/api/products`, `/api/compare`; customer `/api/orders`; `/api/vendor/*`; `/api/admin/*`.
* **Auth.** `POST /api/auth/login` returns a JWT (HS256, 24 h) whose `sub` holds the user id and `role` holds the role. The client sends `Authorization: Bearer <token>`.
* **RBAC.** This is enforced in FastAPI dependencies, not in the UI:
  * `require_roles(Role.admin)` is attached to the whole admin router.
  * `get_approved_vendor` guards vendor routes, so a pending vendor gets 403.
  * Ownership checks live in queries (`WHERE vendor_id = current_vendor`), so another vendor's resource returns **404**, not 403. This avoids leaking that the resource exists.
* **Validation.** Pydantic schemas enforce lengths, ranges (`price > 0`, `mrp >= price`, `quantity 1–100`), formats (email, Indian phone, GSTIN regex), enums, and cross-field rules (a vendor registration needs `store_name`). FastAPI returns 422 with `[{field, message}]`.
* **Errors.** There is one JSON shape: `{"detail": …}`. HTTPException covers 401/403/404/409/422. IntegrityError maps to 409. Other DB errors map to 503 and get logged. Login uses the same error for an unknown email and a wrong password, so attackers can't enumerate users.
* **Pagination and filtering.** These are `page`/`page_size` plus filter and sort query params, and responses include `total`.

## Scaling notes (beyond the assessment)

* Use Alembic migrations instead of `create_all`.
* Put Redis caching on `/api/compare/search` (prices change every few minutes, so a 60 s TTL works well).
* Use Postgres full-text search or `pg_trgm` for product search instead of `ILIKE`.
* Run the scraper workers on a queue (Celery/RQ), one queue per platform, with a per-platform concurrency of 1 to keep the rate limit honest.
* Use a refresh token plus an httpOnly cookie instead of a localStorage JWT.
