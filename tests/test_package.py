from pathlib import Path

import insurgentbench


def test_version():
    assert insurgentbench.__version__ == "0.1.0"


def test_version_file():
    version = Path("VERSION").read_text(encoding="utf-8").strip()
    assert version == insurgentbench.__version__
