"""Raw-data snapshot and loading into PostgreSQL."""

from __future__ import annotations

import gzip
import hashlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"
SNAPSHOT_PATH = REPO_ROOT / "data" / "SNAPSHOT.md"

HF_BASE = "https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data"
SKLIFT_BASE = "https://github.com/maks-sh/scikit-uplift-data/releases/download/x5-v1"

# SHA-256 published by Hugging Face (Git LFS object ids), checked on every snapshot.
X5_FILES: dict[str, str] = {
    "clients.csv.gz": "b8985170e03dc65fa532fb6b8ca6dd70ea5c30c35ea7c1019ee6ea2034d04099",
    "products.csv.gz": "6b72e025ff77974940ebdba63998a4349ae290a33efeb41f29989fdea6e96573",
    "purchases.csv.gz": "1342e14e1aa9d39dc242f1b66c903f0576fd184af9dc5a3bbe932607dc2d8aba",
    "uplift_train.csv.gz": "23aced68634c605acb93a7ab450aabac1a0ce0c8104e59ffed9941109ddc4ccd",
    "uplift_test.csv.gz": "8b98fe6ee94478253f40e7ed7ebbbefeb47c78ab37fd41111f3b35b8b69373e0",
    "uplift_sample_submission.csv.gz": (
        "7dabb06e80f94e00137d694231ee4de1c03994176367d711cb8e7bbb3253a877"
    ),
}


@dataclass(frozen=True)
class FileRecord:
    name: str
    url: str
    size: int
    sha256: str
    rows: int | None


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def count_csv_rows(path: Path) -> int:
    """Data rows in a (gzipped) CSV, excluding the header. Streams; never loads the file."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as fh:
        return sum(1 for _ in fh) - 1


def verify_x5(x5_dir: Path = RAW_DIR / "x5") -> list[FileRecord]:
    records = []
    for name, expected in X5_FILES.items():
        path = x5_dir / name
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing; download it from {HF_BASE}/{name}")
        actual = sha256_of(path)
        if actual != expected:
            raise ValueError(f"{name}: SHA-256 {actual} does not match published {expected}")
        records.append(
            FileRecord(name, f"{HF_BASE}/{name}", path.stat().st_size, actual, count_csv_rows(path))
        )
    return records


RAW_TABLES = ["clients", "products", "purchases", "uplift_train", "uplift_test"]


def load_raw(x5_dir: Path = RAW_DIR / "x5", chunk: int = 1 << 22) -> dict[str, int]:
    """Create the raw schema and stream each gzipped CSV into it with COPY."""
    from uplift.db import ensure_database, pg_connect, run_sql_file

    ensure_database()
    with pg_connect() as conn:
        run_sql_file(conn, REPO_ROOT / "sql" / "01_raw" / "01_create_raw_tables.sql")
        loaded = {}
        for table in RAW_TABLES:
            path = x5_dir / f"{table}.csv.gz"
            with conn.cursor() as cur:
                copy_sql = f"COPY raw.{table} FROM STDIN WITH (FORMAT csv, HEADER true)"
                with cur.copy(copy_sql) as copy, gzip.open(path, "rb") as fh:
                    while block := fh.read(chunk):
                        copy.write(block)
                loaded[table] = cur.rowcount
            conn.commit()
            print(f"raw.{table}: {loaded[table]:,} rows")
    return loaded


def write_snapshot(records: list[FileRecord], downloaded: date) -> None:
    lines = [
        "# Data snapshot",
        "",
        "Raw files live in `data/raw/` and are not committed. This file records exactly what "
        "was used. Re-download from the URLs below and check the SHA-256 to reproduce.",
        "",
        "## X5 RetailHero (core dataset)",
        "",
        "Source: Hugging Face mirror `dllllb/retailhero-uplift` of the X5 Retail Group "
        "RetailHero hackathon data (https://ods.ai/competitions/x5-retailhero-uplift-modeling). "
        f"Downloaded {downloaded.isoformat()}. SHA-256 values match those published by "
        "Hugging Face.",
        "",
        "| File | Data rows | Size (bytes) | SHA-256 | URL |",
        "|---|---:|---:|---|---|",
    ]
    for r in records:
        rows = f"{r.rows:,}" if r.rows is not None else ""
        lines.append(f"| `{r.name}` | {rows} | {r.size:,} | `{r.sha256}` | {r.url} |")
    lines.append("")
    SNAPSHOT_PATH.write_text("\n".join(lines), encoding="utf-8", newline="\n")
