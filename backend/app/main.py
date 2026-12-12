"""FastAPI application entry point.

    uvicorn app.main:app --reload
    -> http://localhost:8000/docs  (interactive OpenAPI docs)
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .config import get_settings
from .database import Base, SessionLocal, engine
from .routers import admin, auth, catalog, compare, orders, vendor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # For the assessment we create tables on boot. In production use migrations
    # (Alembic or `supabase db push` with supabase/schema.sql).
    Base.metadata.create_all(engine)
    if not settings.is_sqlite:
        # Supabase exposes `public` through its REST API with the publishable key. Keep RLS on
        # (with no policies) so only this backend, connecting as the owner, can touch the data.
        with engine.begin() as conn:
            for table in Base.metadata.sorted_tables:
                conn.exec_driver_sql(f'ALTER TABLE public."{table.name}" ENABLE ROW LEVEL SECURITY')
    if settings.auto_seed:
        from .seed import seed

        with SessionLocal() as db:
            seed(db)
    log.info("database: %s", "SQLite (local fallback)" if settings.is_sqlite else "PostgreSQL / Supabase")
    yield


app = FastAPI(
    title="QuickCompare + Marketplace API",
    version="1.0.0",
    description="Quick-commerce price comparison (Blinkit/Zepto/...) and a multi-vendor marketplace.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- error handling
@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": "Validation failed", "errors": errors})


@app.exception_handler(IntegrityError)
async def integrity_handler(_: Request, exc: IntegrityError):
    log.warning("integrity error: %s", exc.orig)
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": "Conflicts with existing data"})


@app.exception_handler(SQLAlchemyError)
async def db_handler(_: Request, exc: SQLAlchemyError):
    log.exception("database error")
    return JSONResponse(status_code=503, content={"detail": "Database error, please retry"})


for r in (auth.router, catalog.router, orders.router, vendor.router, admin.router, compare.router):
    app.include_router(r)


@app.get("/api/health", tags=["meta"])
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("select 1"))
        db_ok = True
    except SQLAlchemyError:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": "sqlite" if settings.is_sqlite else "postgres", "db_ok": db_ok}
