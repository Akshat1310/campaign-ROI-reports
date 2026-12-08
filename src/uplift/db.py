"""Database connections built from environment variables (.env)."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv
from psycopg import sql
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine


def _settings(database: str | None = None) -> dict:
    load_dotenv()
    password = os.environ.get("PGPASSWORD")
    if not password:
        raise RuntimeError("PGPASSWORD is not set: copy .env.example to .env and fill it in")
    return {
        "user": os.environ.get("PGUSER", "postgres"),
        "password": password,
        "host": os.environ.get("PGHOST", "localhost"),
        "port": int(os.environ.get("PGPORT", "5432")),
        "dbname": database or os.environ.get("PGDATABASE", "retail_uplift"),
    }


def get_engine(database: str | None = None) -> Engine:
    s = _settings(database)
    url = URL.create(
        "postgresql+psycopg",
        username=s["user"],
        password=s["password"],
        host=s["host"],
        port=s["port"],
        database=s["dbname"],
    )
    return create_engine(url)


def read_sql(query: str) -> pd.DataFrame:
    """Run a query into a DataFrame and close the engine's connections afterwards."""
    engine = get_engine()
    try:
        return pd.read_sql(query, engine)
    finally:
        engine.dispose()


def pg_connect(database: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(**_settings(database), autocommit=autocommit)


def ensure_database() -> None:
    """Create the project database if it does not exist. Never drops anything."""
    target = _settings()["dbname"]
    with pg_connect("postgres", autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target,)).fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
            print(f"created database {target}")


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    conn.execute(path.read_text(encoding="utf-8"))
    conn.commit()
