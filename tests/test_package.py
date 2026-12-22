from importlib.metadata import version as package_version
from pathlib import Path

import insurgentbench


def test_version():
    assert insurgentbench.__version__ == package_version("insurgentbench")


def test_version_file():
    version = Path("VERSION").read_text(encoding="utf-8").strip()
    assert version == insurgentbench.__version__
