"""Database connection built from environment variables (.env)."""

import os

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine


def get_engine(database: str | None = None) -> Engine:
    load_dotenv()
    url = URL.create(
        "postgresql+psycopg",
        username=os.environ.get("PGUSER", "postgres"),
        password=os.environ.get("PGPASSWORD"),
        host=os.environ.get("PGHOST", "localhost"),
        port=int(os.environ.get("PGPORT", "5432")),
        database=database or os.environ.get("PGDATABASE", "retail_uplift"),
    )
    return create_engine(url)
