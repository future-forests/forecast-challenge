"""
End to end: nbi_to_forecast_table.main() must write a forecast table that is
byte-identical to the reference tables (tests/data/README.md).

If a change of the table is intended, explain it in the commit message and
renew the references (tests/data/README.md). If pandas or numpy is updated in
uv.lock, a difference can be number formatting only: compare the tables with
pandas.testing.assert_frame_equal before renewing.
"""
import hashlib

import pytest

import nbi_to_forecast_table as entry

# SHA-256 of output/nbi_forecast.csv built from the full NBI tables in data/
# (21,030 rows); the same file as the one published on Zenodo.
FULL_TABLE_SHA256 = "ce8126921e153c89e96028cfea506b5dc7980acaf6a3f2de72bb7dc572dc598f"


@pytest.fixture
def run_entry(monkeypatch, tmp_path, repo_root):
    """Run the entry script's main() with its output and figures in tmp_path."""
    def run(**inputs):
        monkeypatch.chdir(repo_root)  # default paths are relative to the repository
        for name, path in inputs.items():
            monkeypatch.setattr(entry, name, path)
        monkeypatch.setattr(entry, "output_path", tmp_path / "nbi_forecast.csv")
        monkeypatch.setattr(entry, "checks_dir", tmp_path / "checks")
        entry.main()
        return tmp_path / "nbi_forecast.csv", tmp_path / "checks"
    return run


def test_sample_plots_match_reference(run_entry, nbi_sample, repo_root):
    table, checks = run_entry(
        NBI6_TREES=nbi_sample / "NBI6_boomgegevens.csv",
        NBI7_TREES=nbi_sample / "NBI7_boomgegevens.csv",
        NBI6_PLOTS=nbi_sample / "NBI6_plotmetingen.csv",
        NBI7_PLOTS=nbi_sample / "NBI7_plotmetingen.csv",
        PERMANENT_PLOTS=nbi_sample / "NBI6_NBI7_permanent.csv",
    )
    reference = repo_root / "tests" / "data" / "forecast_sample_reference.csv"
    assert table.read_text() == reference.read_text()  # pytest shows the differing lines
    assert len(list(checks.glob("dist_*.png"))) == 9


def test_full_table_matches_reference(run_entry):
    table, _ = run_entry()
    assert hashlib.sha256(table.read_bytes()).hexdigest() == FULL_TABLE_SHA256
