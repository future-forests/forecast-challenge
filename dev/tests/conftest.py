"""Shared pytest settings and fixtures (run the tests with: uv run pytest)."""
from pathlib import Path

import matplotlib
import pytest

matplotlib.use("Agg")  # figures are only written to files; no window

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def repo_root():
    """The dev/ folder, which holds the code (the scripts' default paths are relative to it)."""
    return REPO_ROOT


@pytest.fixture
def nbi_sample():
    """Folder with the NBI CSVs of 18 sample plot ids (tests/data/README.md)."""
    return REPO_ROOT / "tests" / "data" / "nbi_sample"
