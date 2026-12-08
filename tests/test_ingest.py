import gzip
import hashlib

from uplift.ingest import count_csv_rows, sha256_of


def test_sha256_matches_hashlib(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"retail" * 1000)
    assert sha256_of(p, chunk=7) == hashlib.sha256(b"retail" * 1000).hexdigest()


def test_count_rows_plain_and_gzip(tmp_path):
    text = "a,b\n1,2\n3,4\n5,6\n"
    plain = tmp_path / "t.csv"
    plain.write_text(text)
    gz = tmp_path / "t.csv.gz"
    with gzip.open(gz, "wt") as fh:
        fh.write(text)
    assert count_csv_rows(plain) == 3
    assert count_csv_rows(gz) == 3


def test_download_verifies_hash_and_skips_verified_files(tmp_path):
    import pytest

    from uplift.ingest import download_file

    source = tmp_path / "source.csv"
    source.write_bytes(b"a,b\n1,2\n")
    good = hashlib.sha256(source.read_bytes()).hexdigest()
    target = tmp_path / "raw" / "copy.csv"

    assert download_file(source.as_uri(), target, good) is True
    assert target.read_bytes() == source.read_bytes()
    assert download_file(source.as_uri(), target, good) is False

    other = tmp_path / "raw" / "other.csv"
    with pytest.raises(ValueError):
        download_file(source.as_uri(), other, "0" * 64)
    assert not other.exists()
    assert not other.with_name("other.csv.part").exists()
