# QuickCompare: quick-commerce price comparison and multi-vendor marketplace

A full-stack submission for the AI-powered quick-commerce aggregator assessment.

| Task | What's delivered | Where |
|---|---|---|
| **1. Price comparison (35)** | Search, product image/name, prices per platform, discount, stock, **lowest-price highlight**, platform name, **last-updated timestamp**, filter & sort, basket comparison, price history. Data pipeline with Playwright / requests / BeautifulSoup collectors, rate limiting, retries, scheduled refresh and **cross-platform product matching**. | `frontend/app/compare`, `backend/scraper`, [docs/DATA_EXTRACTION.md](docs/DATA_EXTRACTION.md) |
| **2. Multi-vendor marketplace (30)** | Customer (listing, details, search, category filter, cart, checkout, order history), Vendor (registration, product CRUD, price & inventory, orders, status updates), Admin (vendors approve/reject/suspend, products, categories, all orders). **Bonus:** vendor-wise order splitting, commission calculation, settlement runs. 2 approved vendors and 12 products are seeded. | `frontend/app/{shop,cart,checkout,orders,vendor,admin}`, `backend/app` |
| **3. Backend & DB (15)** | FastAPI REST API (44 endpoints), PostgreSQL/Supabase schema (16 tables incl. all 11 required entities), JWT auth + role-based access, Pydantic validation, consistent error handling, 25 automated tests. | `backend/app`, `supabase/schema.sql`, [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| **4. AI tools & GitHub (10)** | AI-agent workflow, meaningful commit history, README, `.env` management, CI, Docker, deployment guide. | [docs/AI_DEVELOPMENT.md](docs/AI_DEVELOPMENT.md), `.github/workflows` |
| **5. Technical explanation (10)** | Walkthrough script and likely Q&A. | [docs/TECHNICAL_EXPLANATION.md](docs/TECHNICAL_EXPLANATION.md) |

![Price comparison](docs/screenshots/compare_basket.png)

---

## Quick start (about 3 minutes)

Prerequisites: Python 3.12+ and Node 20+.

```bash
# 1. Backend API -> http://localhost:8000  (OpenAPI docs at /docs)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # leave DATABASE_URL empty to use local SQLite
uvicorn app.main:app --reload   # creates tables + seeds demo data on first start

# 2. Frontend -> http://localhost:3000
cd ../frontend
cp .env.example .env.local      # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev
```

### Demo accounts (password for all: `Password123!`)

| Role | Email | Notes |
|---|---|---|
| Customer | `customer@demo.com` | has 2 past orders |
| Vendor | `freshmart@demo.com` | approved, 10% commission |
| Vendor | `dailyneeds@demo.com` | approved, 12% commission |
| Vendor | `newstore@demo.com` | **pending**, approve it from the Admin → Vendors tab |
| Admin | `admin@demo.com` | |

The home page has one-click login links for each account.

---

## Connecting Supabase (PostgreSQL)

The app reads one variable, `DATABASE_URL`. If it's empty, the app falls back to SQLite so it runs with zero setup.

1. Create a Supabase project. Then go to **Project Settings → Database → Connection string → URI**.
2. Paste the string into `backend/.env`:
   ```env
   DATABASE_URL=postgresql://postgres.<project-ref>:<db-password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
   - The pooler URL (port **6543**) suits hosted/serverless APIs. The app turns off psycopg prepared statements automatically, because PgBouncer's transaction mode doesn't support them.
   - The direct/session URL (port **5432**) also works for a long-running server.
3. Create the tables. Use either of these:
   - Start the API. It runs `create_all` on boot and seeds demo data when `AUTO_SEED=true`.
   - Or open the Supabase SQL Editor, paste [`supabase/schema.sql`](supabase/schema.sql) and run it. This also **enables RLS** so the public Supabase REST API can't touch these tables. Then run `python -m app.seed`.
4. Check the connection: `GET http://localhost:8000/api/health` → `{"database":"postgres","db_ok":true}`.

`backend/.env` and the root `Supabase.txt` are git-ignored, so credentials never get committed.

**Frontend Supabase client (optional).** The Next.js app also has `@supabase/ssr` helpers in `frontend/utils/supabase/` (`client.ts` for the browser, `server.ts` for Server Components) and a `middleware.ts` that refreshes the Supabase Auth cookie on each request. Set `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` in `frontend/.env.local`. If they're unset, the middleware does nothing. The marketplace still reads all of its data through the FastAPI API. Because `schema.sql` enables RLS with no policies, the publishable key can't read those tables directly; to expose a table to it, add a `select` policy.

---

## Project structure

```
backend/
  app/
    main.py            FastAPI app, CORS, error handlers, startup (create tables, seed)
    config.py          Settings from env (DATABASE_URL, JWT, scraper options)
    database.py        SQLAlchemy engine/session (Supabase pooler-safe)
    models.py          16 tables: marketplace + price comparison
    schemas.py         Pydantic request/response models = input validation
    security.py        PBKDF2 password hashing, JWT
    deps.py            current user, require_roles(), approved-vendor guard
    routers/           auth, catalog, orders, vendor, admin, compare
    services/orders.py checkout, order splitting, commissions, status state machine
    services/settlement.py vendor payouts
    seed.py            demo data
  scraper/
    base.py            RawListing, rate limiter, retries, robots.txt, block detection
    browser.py         Playwright collector (captures the SPA's JSON responses)
    platforms.py       Blinkit / Zepto configs + platform registry
    http_api.py        requests-based JSON API client (pagination, 429/Retry-After)
    extract.py         JSON walker + BeautifulSoup (JSON-LD, __NEXT_DATA__, CSS cards)
    matching.py        brand + pack-size blocking, fuzzy title matching
    pipeline.py        collect → match → upsert → history → audit log
    scheduler.py       APScheduler worker / one-shot CLI
    mock.py            offline fixture collector (assessment sample data)
  tests/               25 pytest tests
frontend/              Next.js 15 (App Router) + Tailwind
  app/compare          price comparison (+ /compare/[id] detail & history)
  app/shop, cart, checkout, orders   customer
  app/vendor           vendor dashboard
  app/admin            admin dashboard
supabase/schema.sql    PostgreSQL DDL generated from the models
docs/                  architecture, data extraction, AI workflow, explanation notes
```

## API overview

Full interactive docs are at **`/docs`** (Swagger) once the backend is running.

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/register` · `POST /api/auth/login` · `GET /api/auth/me` |
| Price compare (public) | `GET /api/platforms` · `GET /api/compare/search?q&platforms&in_stock_only&min_price&max_price&sort` · `GET /api/compare/products/{id}` · `POST /api/compare/cart` |
| Catalogue (public) | `GET /api/products?q&category&vendor&min_price&max_price&in_stock&sort&page` · `GET /api/products/{id}` · `GET /api/categories` · `GET /api/vendors` |
| Customer | `POST /api/orders/checkout` · `GET /api/orders` · `GET /api/orders/{id}` · `POST /api/orders/{id}/cancel` |
| Vendor | `GET /api/vendor/me` · `GET/POST /api/vendor/products` · `PATCH/DELETE /api/vendor/products/{id}` · `PUT /api/vendor/products/{id}/inventory` · `GET /api/vendor/orders` · `PATCH /api/vendor/orders/{id}/status` · `GET /api/vendor/earnings` |
| Admin | vendors: list / approve / reject / suspend / commission · products: list / moderate / delete · categories: CRUD · `GET /api/admin/orders` · `GET /api/admin/commissions` · settlements: run / list / mark-paid · `GET /api/admin/stats` · `POST /api/admin/scrape/refresh` · `GET /api/admin/scrape/runs` |

## Price data pipeline

```bash
cd backend
python -m scraper.scheduler --once              # one refresh (SCRAPER_MODE from .env, default mock)
python -m scraper.scheduler                     # worker: refresh every REFRESH_INTERVAL_MINUTES
# live browser collectors (only where permitted - see docs/DATA_EXTRACTION.md)
pip install -r requirements-scraper.txt && python -m playwright install chromium
python -m scraper.scheduler --once --mode live
```

`mock` mode replays [`scraper/data/mock_listings.json`](backend/scraper/data/mock_listings.json). That fixture holds the assessment's sample prices, with titles that deliberately differ per platform, and runs through the **same** matching, upsert and history code as live data. Admins can also trigger a refresh from the UI.

## Tests and quality

```bash
cd backend && pytest -q        # 25 tests: matching, compare, RBAC, checkout split, commissions, settlement
ruff check .                   # lint
cd ../frontend && npm run typecheck && npm run build
```

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs all of these on every push and pull request.

## Deployment

| Piece | Suggested host | Notes |
|---|---|---|
| Database | **Supabase** | Run `supabase/schema.sql`, copy the pooler URI into `DATABASE_URL` |
| API | Render / Railway / Fly.io (Docker) | `backend/Dockerfile`. Set `DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS=https://<your-frontend>`, `AUTO_SEED=false` after the first deploy |
| Frontend | **Vercel** | Root directory `frontend`. Set `NEXT_PUBLIC_API_URL=https://<your-api>` |
| Price refresh | Render cron job, or the [GitHub Actions schedule](.github/workflows/price-refresh.yml) | `python -m scraper.scheduler --once`. Set secret `DATABASE_URL` and variable `ENABLE_PRICE_REFRESH=true` |

## Environment variables

Every option is documented in [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example). Real `.env` files are git-ignored. In production, generate a long random `JWT_SECRET` and never reuse the dev one.

## A note on data sources

Blinkit and Zepto don't offer public APIs, and they protect their apps with bot detection. This project **does not** try to defeat CAPTCHAs, Cloudflare challenges or other access controls. The collectors check robots.txt, rate-limit themselves, and **stop** for that platform as soon as they're challenged. When that happens, the last good prices stay visible with their real "last updated" time. For production, the recommended sources are partner, affiliate or data-licensing feeds (pluggable via `PARTNER_FEEDS`). See [docs/DATA_EXTRACTION.md](docs/DATA_EXTRACTION.md).
