from uplift.build import build_files


def test_build_files_run_in_layer_then_number_order(tmp_path):
    for rel in ["03_mart/02_b.sql", "02_clean/02_b.sql", "03_mart/01_a.sql", "02_clean/01_a.sql"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("SELECT 1;")
    order = [p.relative_to(tmp_path).as_posix() for p in build_files(tmp_path)]
    assert order == [
        "02_clean/01_a.sql",
        "02_clean/02_b.sql",
        "03_mart/01_a.sql",
        "03_mart/02_b.sql",
    ]
