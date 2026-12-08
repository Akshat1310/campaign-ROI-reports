"""Raw-data snapshot and loading into PostgreSQL."""

from __future__ import annotations

import gzip
import hashlib
import urllib.request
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

# Hillstrom MineThatData e-mail experiment (Phase 4b). The author's original CSV is loaded;
# the scikit-uplift copy (what sklift.datasets.fetch_hillstrom downloads) holds the same rows.
HILLSTROM_DIR = RAW_DIR / "hillstrom"
HILLSTROM_FILES: dict[str, tuple[str, str]] = {
    "minethatdata_original.csv": (
        "http://www.minethatdata.com/"
        "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv",
        "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece",
    ),
    "hillstorm_no_indices.csv.gz": (
        "https://github.com/maks-sh/scikit-uplift-data/releases/download/"
        "hillstrom-v1/hillstorm_no_indices.csv.gz",
        "bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f",
    ),
}
HILLSTROM_COLUMNS = (
    "recency, history_segment, history, mens, womens, zip_code, newbie, channel, segment, "
    "visit, conversion, spend"
)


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


def download_file(url: str, path: Path, expected: str, chunk: int = 1 << 20) -> bool:
    """Download url to path unless a file with the expected SHA-256 is already there.

    Streams to a temporary file and renames it only after the hash matches, so an interrupted
    or altered download never leaves a file that looks valid. Returns True if it downloaded.
    """
    if path.exists() and sha256_of(path) == expected:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    digest = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": "campaign-measurement-benchmark"})
    with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as out:
        while block := response.read(chunk):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != expected:
        partial.unlink()
        raise ValueError(f"{url}: SHA-256 {digest.hexdigest()} does not match {expected}")
    partial.replace(path)
    return True


def download_all(raw_dir: Path = RAW_DIR) -> int:
    """Fetch every X5 and Hillstrom file recorded in data/SNAPSHOT.md; skip verified files."""
    jobs = [(f"{HF_BASE}/{name}", raw_dir / "x5" / name, sha) for name, sha in X5_FILES.items()]
    for name, (url, sha) in HILLSTROM_FILES.items():
        jobs.append((url, raw_dir / "hillstrom" / name, sha))
    fetched = 0
    for url, path, sha in jobs:
        done = download_file(url, path, sha)
        fetched += done
        print(f"{'downloaded' if done else 'already verified'}: {path.relative_to(REPO_ROOT)}")
    return fetched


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


def verify_hillstrom(directory: Path = HILLSTROM_DIR) -> list[FileRecord]:
    """Check both Hillstrom copies against the SHA-256 recorded at download (2026-12-08)."""
    records = []
    for name, (url, expected) in HILLSTROM_FILES.items():
        path = directory / name
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing; download it from {url}")
        actual = sha256_of(path)
        if actual != expected:
            raise ValueError(f"{name}: SHA-256 {actual} does not match recorded {expected}")
        records.append(FileRecord(name, url, path.stat().st_size, actual, count_csv_rows(path)))
    return records


def load_hillstrom(directory: Path = HILLSTROM_DIR) -> int:
    """Create raw.hillstrom, COPY the original CSV into it and (re)create its mart views."""
    from uplift.db import ensure_database, pg_connect, run_sql_file

    verify_hillstrom(directory)
    ensure_database()
    with pg_connect() as conn:
        run_sql_file(conn, REPO_ROOT / "sql" / "01_raw" / "02_create_hillstrom.sql")
        with conn.cursor() as cur:
            options = "FORMAT csv, HEADER true"
            copy_sql = f"COPY raw.hillstrom ({HILLSTROM_COLUMNS}) FROM STDIN WITH ({options})"
            with cur.copy(copy_sql) as copy:
                copy.write((directory / "minethatdata_original.csv").read_bytes())
            rows = cur.rowcount
        conn.commit()
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        for view in ("03_v_hillstrom_customers.sql", "04_v_hillstrom_targeting_a.sql"):
            run_sql_file(conn, REPO_ROOT / "sql" / "05_views" / view)
    print(f"raw.hillstrom: {rows:,} rows")
    return rows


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


def _table(records: list[FileRecord]) -> list[str]:
    lines = [
        "| File | Data rows | Size (bytes) | SHA-256 | URL |",
        "|---|---:|---:|---|---|",
    ]
    for r in records:
        rows = f"{r.rows:,}" if r.rows is not None else ""
        lines.append(f"| `{r.name}` | {rows} | {r.size:,} | `{r.sha256}` | {r.url} |")
    return lines


def write_snapshot(
    records: list[FileRecord],
    downloaded: date,
    hillstrom: list[FileRecord] | None = None,
    hillstrom_downloaded: date | None = None,
) -> None:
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
        *_table(records),
        "",
    ]
    if hillstrom:
        lines += [
            "## Hillstrom MineThatData e-mail experiment (replication, Phase 4b)",
            "",
            "Source: Kevin Hillstrom, MineThatData E-Mail Analytics and Data Mining Challenge "
            "(https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html). "
            f"Downloaded {hillstrom_downloaded.isoformat()}: the author's original CSV and the "
            "scikit-uplift copy used by `sklift.datasets.fetch_hillstrom` (MD5 "
            "`a68a81291f53a14f4e29002629803ba3`, as published in scikit-uplift 0.6.0). The two "
            "files hold identical rows (checked value by value); the original is loaded. "
            "SHA-256 values were computed at download.",
            "",
            *_table(hillstrom),
            "",
        ]
    SNAPSHOT_PATH.write_text("\n".join(lines), encoding="utf-8", newline="\n")
