"""
check_submission.py (at the repository root): the example submissions pass, broken copies fail.
"""
import gzip
import shutil

import pytest

from check_submission import VARIABLES, check_submission, find_submissions, main
from nbi.inventory import TABLE_COLUMNS


@pytest.fixture
def examples(repo_root):
    """The synthetic example submissions at the repository root."""
    return repo_root.parent / "example_submission"


def write_submission(folder, model_id, lines, description="synthetic test model"):
    """A submission from CSV lines (header included) and its description file."""
    path = folder / f"{model_id}.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    (folder / f"{model_id}_description.txt").write_text(description)
    return path


HEADER = "plot_id,species_code,year,variable,member,prediction"


def five_years(plot="1", species="GD", variable="basal_area_m2_ha", member=1, value="10.0"):
    return [f"{plot},{species},{y},{variable},{member},{value}" for y in range(2022, 2027)]


def test_variables_are_the_twelve_of_the_protocol():
    assert VARIABLES == [
        "n_stems_patch", "dbh_min_cm", "dbh_mean_cm", "dbh_max_cm", "basal_area_m2_ha",
        "volume_growth_m3_ha_yr", "dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm",
        "recruitment_stems_ha", "harvest_stems_patch", "mortality_stems_patch",
    ]


def test_variables_match_the_forecast_table_columns():
    """The checker writes the names out (it runs without dev/); they must stay those of nbi_forecast.csv."""
    assert VARIABLES == TABLE_COLUMNS[TABLE_COLUMNS.index("n_stems_patch"):]


@pytest.mark.parametrize("model_id, members", [("AB1", 5), ("CD2", 1)])
def test_examples_pass(examples, model_id, members):
    report, summary = check_submission(examples / f"{model_id}.csv.gz")
    assert not report.errors and not report.warnings
    assert f"{members} member(s)" in summary


def test_valid_minimal_submission(tmp_path):
    path = write_submission(tmp_path, "XY1", [HEADER, *five_years(member=1), *five_years(member=2)])
    report, _ = check_submission(path)
    assert not report.errors and not report.warnings


def test_format_errors(tmp_path):
    lines = [
        HEADER,
        *five_years()[:4],                                # 2026 missing
        "1,GD,2021,basal_area_m2_ha,1,9.0",               # year outside 2022-2026
        "1,GD,2022,height_m,1,9.0",                       # unknown variable
        "x,GD,2022,dbh_mean_cm,1,20",                     # plot id not an integer
        "1,GD,2022,dbh_mean_cm,0,20",                     # member < 1
        "1,GD,2022,dbh_max_cm,1,nan",                     # not a finite number
        "1,GD,2022,dbh_min_cm,1,",                        # empty value
        "1,GD,2022,basal_area_m2_ha,1,10.0",              # duplicate
        "1,GD,2022,basal_area_m2_ha,3,10.0",              # members 1 and 3, no 2
    ]
    report, _ = check_submission(write_submission(tmp_path, "XY1", lines))
    kinds = " | ".join(report.errors)
    for expected in ("year outside", "unknown variable", "plot_id is not an integer", "member is not",
                     "not a finite number", "empty values", "duplicate row", "do not run from 1 to N",
                     "not every year"):
        assert expected in kinds, expected


def test_file_errors(tmp_path):
    path = write_submission(tmp_path, "LONG", [HEADER, *five_years()])
    report, _ = check_submission(path)
    assert "model_id is not three characters" in report.errors
    (tmp_path / "LONG_description.txt").unlink()
    report, _ = check_submission(path)
    assert "description file missing" in report.errors
    wide = write_submission(tmp_path, "XY2", ["plot_id,species_code,year,basal_area_m2_ha", "1,GD,2022,10"])
    report, _ = check_submission(wide)
    assert any(kind.startswith("columns are not") for kind in report.errors)


def test_header_only_fails(tmp_path):
    report, _ = check_submission(write_submission(tmp_path, "XY1", [HEADER]))
    assert "no rows" in report.errors


def test_incomplete_member_is_a_warning(tmp_path):
    lines = [HEADER, *five_years(member=1), *five_years(member=2),
             *five_years(species="EI", member=1)]  # EI only in member 1
    report, _ = check_submission(write_submission(tmp_path, "XY1", lines))
    assert not report.errors and report.warnings


def test_against_the_forecast_table(tmp_path, examples):
    table = tmp_path / "nbi_forecast.csv"
    table.write_text("plot_id,survey,species_code\n10234,NBI7,GD\n10234,NBI7,EI\n20481,NBI6,EI\n")
    shutil.copy(examples / "CD2.csv.gz", tmp_path)
    shutil.copy(examples / "CD2_description.txt", tmp_path)
    report, summary = check_submission(tmp_path / "CD2.csv.gz", forecast_table=table)
    assert "plot_id without NBI7 rows in nbi_forecast.csv" in report.errors  # 20481 (NBI6 only), 30517
    assert "species_code not in nbi_forecast.csv" in report.errors  # BU
    assert "of 1 plots" in summary


def test_find_submissions_in_a_folder(tmp_path, examples):
    files, problems = find_submissions([examples, tmp_path / "missing", tmp_path])
    assert [f.name for f in files] == ["AB1.csv.gz", "CD2.csv.gz"]
    assert len(problems) == 2  # the missing path, the empty folder


def test_main_checks_every_model_of_a_folder(tmp_path, examples, monkeypatch, capsys):
    for name in ("AB1.csv.gz", "AB1_description.txt", "CD2.csv.gz"):  # CD2 without its description
        shutil.copy(examples / name, tmp_path)
    monkeypatch.setattr("sys.argv", ["check_submission.py", str(tmp_path)])
    with pytest.raises(SystemExit) as exit_:
        main()
    out = capsys.readouterr().out
    assert exit_.value.code == 1
    assert "1 of 2 submissions OK; failed: CD2.csv.gz" in out


def test_main_passes_the_examples_folder(examples, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["check_submission.py", str(examples)])
    with pytest.raises(SystemExit) as exit_:
        main()
    assert exit_.value.code == 0
    assert "2 of 2 submissions OK" in capsys.readouterr().out
