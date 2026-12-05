from uplift import SEED
from uplift.__main__ import STEPS


def test_package_imports():
    assert isinstance(SEED, int)
    assert "check-db" in STEPS
