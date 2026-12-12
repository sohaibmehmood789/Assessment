"""Generate supabase/schema.sql (PostgreSQL DDL) from the SQLAlchemy models.

    python scripts/generate_schema.py > ../supabase/schema.sql
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from app import models  # noqa: E402,F401
from app.database import Base  # noqa: E402

dialect = postgresql.dialect()
print("-- Generated from backend/app/models.py - do not edit by hand.")
print("-- Apply in Supabase: SQL Editor -> paste -> Run (or psql \"$DATABASE_URL\" -f supabase/schema.sql)\n")
for table in Base.metadata.sorted_tables:
    print(str(CreateTable(table).compile(dialect=dialect)).strip() + ";\n")
    for idx in sorted(table.indexes, key=lambda i: i.name):
        print(str(CreateIndex(idx).compile(dialect=dialect)).strip() + ";")
    print()
