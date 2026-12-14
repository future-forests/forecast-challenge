"""
check_submission.py (at the repository root): the example submissions pass, broken copies fail.
"""
import gzip
import io
import shutil
import tarfile
import zipfile

import pytest

import check_submission as checker
from check_submission import VARIABLES, check_submission, closest_variable, find_submissions, main
from nbi.inventory import TABLE_COLUMNS


@pytest.fixture
def examples(repo_root):
    """The synthetic example submissions at the repository root."""
    return repo_root.parent / "example_submission"


DESCRIPTION = ("Synthetic test model. A linear growth model initialised from the NBI7 rows; "
               "members differ in the growth parameters. Species mapping: Pinus sylvestris = GD.")


def write_submission(folder, model_id, lines, description=DESCRIPTION):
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
        "n_stems_ha", "dbh_min_cm", "dbh_mean_cm", "dbh_max_cm", "basal_area_m2_ha",
        "volume_growth_m3_ha_yr", "dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm",
        "recruitment_stems_ha", "harvest_stems_ha", "mortality_stems_ha",
    ]


def test_variables_match_the_forecast_table_columns():
    """The checker writes the names out (it runs without dev/); they must stay those of nbi_forecast.csv."""
    assert VARIABLES == TABLE_COLUMNS[TABLE_COLUMNS.index("n_stems_ha"):]


@pytest.mark.parametrize("model_id, members", [("AB1", 5), ("CD2", 1)])
def test_examples_pass(examples, model_id, members):
    report, summary = check_submission(examples / f"{model_id}.csv.gz")
    assert not report.errors
    assert f"{members} member(s)" in summary


@pytest.mark.xfail(strict=True, reason="the examples give cumulative mortality_stems_ha (stems died since NBI7); "
                                       "README section 3 asks for annual values")
@pytest.mark.parametrize("model_id", ["AB1", "CD2"])
def test_examples_give_no_warning(examples, model_id):
    report, _ = check_submission(examples / f"{model_id}.csv.gz")
    assert not report.warnings


def test_valid_minimal_submission(tmp_path):
    path = write_submission(tmp_path, "XY1", [HEADER, *five_years(member=1), *five_years(member=2)])
    report, _ = check_submission(path)
    assert not report.errors and not report.warnings


def errors_with(report, text):
    """The examples of the error kinds that contain text."""
    return [e for kind, examples in report.errors.items() if text in kind for e in examples]


def test_row_errors(tmp_path):
    lines = [
        HEADER,
        *five_years(),
        "1,GD,2021,basal_area_m2_ha,1,9.0",               # year outside 2022-2026
        "1,GD,2022.0,dbh_mean_cm,1,9.0",                  # year written as a decimal (pandas)
        "1,GD,2022,Basal_area_m2_ha,1,9.0",               # unknown variable (upper case)
        "x,GD,2022,dbh_mean_cm,1,20",                     # plot id not an integer
        "1,GD,2022,dbh_mean_cm,0,20",                     # member < 1
        "1,GD,2022,dbh_max_cm,1.0,20",                    # member written as a decimal
        "1,GD,2022,dbh_max_cm,1,nan",                     # not a finite number
        "1,GD,2022,dbh_min_cm,1,",                        # empty value
    ]
    report, summary = check_submission(write_submission(tmp_path, "XY1", lines))
    for expected in ("year outside", "year is not an integer", "unknown variable", "plot_id is not an integer",
                     "member below 1", "member is not an integer", "not a finite number", "empty values"):
        assert errors_with(report, expected), expected
    assert "line 8: 2022.0 (write 2022)" in errors_with(report, "year is not an integer")
    assert "did you mean basal_area_m2_ha?" in errors_with(report, "unknown variable")[0]
    # The wrong rows are not reported again as missing years or members; a note says why.
    assert len(report.errors) == 8
    assert "8 of 13 rows have errors" in report.notes[0]
    assert "5 plot × species × year × variable values" in summary


def test_years_and_members_of_valid_rows(tmp_path):
    lines = [
        HEADER,
        *five_years()[:4],                                # 2026 missing
        "1,GD,2022,basal_area_m2_ha,1,10.0",              # duplicate
        *five_years(member=3),                            # members 1 and 3, no 2
    ]
    report, _ = check_submission(write_submission(tmp_path, "XY1", lines))
    assert "combine them into one row" in next(k for k in report.errors if k.startswith("duplicate rows"))
    assert errors_with(report, "members are not numbered 1 to N = 3") == ["no member 2"]
    assert errors_with(report, "missing years") == ["plot 1, GD, basal_area_m2_ha, member 1: no 2026"]
    assert not report.warnings  # members 1 and 3 give the same series: no warning on top of the errors


def test_at_most_100_members(tmp_path):
    lines = [HEADER, *(row for m in range(1, 102) for row in five_years(member=m))]
    report, summary = check_submission(write_submission(tmp_path, "XY1", lines))
    assert errors_with(report, "member above 100") == [f"line {i}: 101" for i in range(502, 507)]
    assert "100 member(s)" in summary  # members 1-100 are valid


def test_each_kind_keeps_five_examples_and_counts_all(tmp_path, capsys):
    lines = [HEADER, *(f"1,GD,{y},dbh_mean_cm,1,{v}" for v in ("NA", "Inf") for y in range(2022, 2027))]
    report, _ = check_submission(write_submission(tmp_path, "XY1", lines))
    kind = next(k for k in report.errors if k.startswith("prediction is not a finite number"))
    assert len(report.errors[kind]) == 5 and report.counts[kind] == 10
    report.print()
    assert "... and 5 more" in capsys.readouterr().out


@pytest.mark.parametrize("header, expected", [
    ("\ufeff" + HEADER, "byte order mark"),
    (HEADER.replace(",", ";"), "separated by ';'"),
    ("," + HEADER, "row index"),
    ("plot_id,species_code,year,member,basal_area_m2_ha", "wide format"),
    ("plot_id,species,year,variable,member,prediction", "missing species_code; not expected 'species'"),
    (HEADER + ",", "every line ends with a comma"),
    (HEADER.replace(",", ", "), "spaces around them"),
])
def test_header_problems_are_explained(tmp_path, header, expected):
    report, _ = check_submission(write_submission(tmp_path, "XY1", [header, "1,GD,2022,basal_area_m2_ha,1,1"]))
    assert expected in errors_with(report, "columns are not")[0]


def test_rows_with_a_decimal_comma_are_not_read_as_other_values(tmp_path):
    """A decimal comma in a file separated by ',' splits the prediction in two: 10,5 is not read as 10."""
    lines = [HEADER, *(f"1,GD,{y},basal_area_m2_ha,1,10,5" for y in range(2022, 2027))]
    report, summary = check_submission(write_submission(tmp_path, "XY1", lines))
    assert errors_with(report, "rows with more or fewer than 6 values") == [
        f"line {i}: 1,GD,{y},basal_area_m2_ha,1,10,5" for i, y in zip(range(2, 7), range(2022, 2027))]
    assert summary == ""  # no valid row


@pytest.mark.parametrize("prediction", ["10,5", "1,234.5"])  # quoted, as pandas writes them
def test_prediction_with_a_comma(tmp_path, prediction):
    lines = [HEADER, *five_years()[:4], f'1,GD,2026,basal_area_m2_ha,1,"{prediction}"']
    report, _ = check_submission(write_submission(tmp_path, "XY1", lines))
    assert errors_with(report, "prediction with a comma: write decimals with a point") == [f"line 6: {prediction}"]


@pytest.mark.parametrize("name, suggested", [
    ("Basal_area_m2_ha", "basal_area_m2_ha"),
    ("ingrowth_stems_ha", "recruitment_stems_ha"),
    ("volume_increment_m3_ha_yr", "volume_growth_m3_ha_yr"),
    ("dbh_increment_cm", "dbh_growth_mean_cm"),  # among the three dbh_growth variables
])
def test_variable_suggestions(name, suggested):
    assert suggested in closest_variable(name)


@pytest.mark.parametrize("name", ["volume_m3_ha", "height_mean_m", "stem_number_ha"])
def test_no_suggestion_for_other_quantities(name):
    """Not 'did you mean volume_growth_m3_ha_yr?' for a volume: that would invite a wrong renaming."""
    assert closest_variable(name) == ""


def test_tar_archive_and_double_compression_are_explained(tmp_path):
    csv_bytes = (HEADER + "\n" + "\n".join(five_years()) + "\n").encode()
    info = tarfile.TarInfo("XY1.csv")
    info.size = len(csv_bytes)
    with tarfile.open(tmp_path / "XY1.csv.gz", "w:gz") as tar:
        tar.addfile(info, io.BytesIO(csv_bytes))
    (tmp_path / "XY1_description.txt").write_text(DESCRIPTION)
    report, _ = check_submission(tmp_path / "XY1.csv.gz")
    assert "it is a tar archive" in errors_with(report, "not a gzip-compressed CSV")[0]
    (tmp_path / "XY1.csv.gz").write_bytes(gzip.compress(gzip.compress(csv_bytes)))
    report, _ = check_submission(tmp_path / "XY1.csv.gz")
    assert "it is compressed twice" in errors_with(report, "not a gzip-compressed CSV")[0]


@pytest.mark.parametrize("encoding, expected", [("cp1252", "line 2 has a character"), ("utf-16", "UTF-16")])
def test_description_not_utf8_is_an_error(tmp_path, encoding, expected):
    path = write_submission(tmp_path, "XY1", [HEADER, *five_years()])
    (tmp_path / "XY1_description.txt").write_bytes("Growth model\nby Müller and Lefèvre".encode(encoding))
    report, _ = check_submission(path)  # no UnicodeDecodeError
    assert expected in errors_with(report, "description file is not UTF-8 text")[0]


def test_description_with_another_extension(tmp_path):
    path = write_submission(tmp_path, "XY1", [HEADER, *five_years()])
    (tmp_path / "XY1_description.txt").rename(tmp_path / "XY1_description.docx")
    report, _ = check_submission(path)
    assert "found XY1_description.docx" in errors_with(report, "description file missing")[0]
    (tmp_path / "XY1_description.docx").rename(tmp_path / "XY1.txt")
    report, _ = check_submission(path)
    assert "found XY1.txt" in errors_with(report, "description file missing")[0]


def test_very_short_description_is_a_warning(tmp_path):
    report, _ = check_submission(write_submission(tmp_path, "XY1", [HEADER, *five_years()], description="TODO\n"))
    assert not report.errors
    [(kind, examples)] = report.warnings.items()
    assert "very short" in kind and examples == ["XY1_description.txt: 4 characters"]


def test_file_not_gzip_compressed(tmp_path):
    path = tmp_path / "XY1.csv.gz"
    path.write_text(HEADER + "\n")
    (tmp_path / "XY1_description.txt").write_text("synthetic test model")
    report, _ = check_submission(path)
    assert "it is not compressed" in errors_with(report, "not gzip-compressed")[0]


def test_file_errors(tmp_path):
    path = write_submission(tmp_path, "LONG", [HEADER, *five_years()])
    report, _ = check_submission(path)
    assert errors_with(report, "model_id is not three characters")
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
    assert errors_with(report, "species_code not in nbi_forecast.csv")  # BU
    assert "of 1 plots" in summary


@pytest.mark.parametrize("content, expected", [
    (None, "No such file"),
    (b"plot_id,elevation_m\n1,3\n", "no column survey, species_code: give nbi_forecast.csv"),
    (gzip.compress(b"plot_id,survey,species_code\n1,NBI7,GD\n"), "not a CSV text file"),
])
def test_wrong_forecast_table_is_explained(tmp_path, examples, monkeypatch, capsys, content, expected):
    table = tmp_path / "table.csv"
    if content is not None:
        table.write_bytes(content)
    monkeypatch.setattr("sys.argv", ["check_submission.py", str(examples), "--forecast-table", str(table)])
    with pytest.raises(SystemExit) as exit_:
        main()  # no traceback
    assert exit_.value.code == 2
    assert expected in capsys.readouterr().err


def test_find_submissions_in_a_folder(tmp_path, examples):
    work = tmp_path / "work"
    work.mkdir()
    files, problems, _ = find_submissions([examples, tmp_path / "missing", tmp_path], work)
    assert [f.name for f, _ in files] == ["AB1.csv.gz", "CD2.csv.gz"]
    assert len(problems) == 2  # the missing path, the empty folder


def test_other_files_of_a_folder_are_named(tmp_path):
    for name in ("UC1.csv", "submission.zip", "UC1_description.txt"):
        (tmp_path / name).write_text("x")
    files, problems, notes = find_submissions([tmp_path], tmp_path)
    assert not files and problems == [f"no *.csv.gz file in folder {tmp_path}"]
    assert notes[0].startswith(f"not checked in {tmp_path}: UC1.csv, submission.zip (")


def test_main_checks_the_files_of_a_zip(tmp_path, examples, monkeypatch, capsys):
    """A zip, as it may be uploaded: with a folder inside, and the ._ files of macOS."""
    archive = tmp_path / "submission.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for name in ("AB1.csv.gz", "AB1_description.txt", "CD2.csv.gz", "CD2_description.txt"):
            z.write(examples / name, f"my_models/{name}")
        z.writestr("__MACOSX/my_models/._AB1.csv.gz", b"\x00\x05\x16\x07")
    monkeypatch.setattr("sys.argv", ["check_submission.py", str(archive)])
    with pytest.raises(SystemExit) as exit_:
        main()
    out = capsys.readouterr().out
    assert exit_.value.code == 0
    assert f"== {archive}/my_models/AB1.csv.gz" in out
    assert "2 of 2 submissions OK" in out


def test_zip_without_submission(tmp_path):
    archive = tmp_path / "submission.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("AB1.csv", HEADER)
    files, problems, _ = find_submissions([archive], tmp_path)
    assert not files and problems == [f"no <model_id>.csv.gz file in {archive} (found AB1.csv)"]
    archive.write_text("not a zip")
    files, problems, _ = find_submissions([archive], tmp_path)
    assert problems[0].startswith(f"cannot open {archive} as a zip archive")


# Plausibility (warnings): one plot and species, member 1, the same value in every year.
PLAUSIBLE = {"n_stems_ha": 111, "dbh_min_cm": 8, "dbh_mean_cm": 14.4, "dbh_max_cm": 21,
             "basal_area_m2_ha": 1.9}  # basal area 1.05 times n x pi/4 x dbh_mean^2


def stand(**changes):
    values = {**PLAUSIBLE, **changes}
    return [HEADER, *(row for var, value in values.items() for row in five_years(variable=var, value=value))]


def warnings_with(report, text):
    return [e for kind, examples in report.warnings.items() if text in kind for e in examples]


def test_plausible_values_give_no_warning(tmp_path):
    report, _ = check_submission(write_submission(tmp_path, "XY1", stand()))
    assert not report.errors and not report.warnings


@pytest.mark.parametrize("changes, expected", [
    ({"n_stems_ha": 111 * 0.1257, "basal_area_m2_ha": 1.9 * 0.1257}, ["values far from those of NBI7"]),
    ({"dbh_min_cm": 80, "dbh_mean_cm": 144, "dbh_max_cm": 210},
     ["values far from those of NBI7", "basal_area_m2_ha does not match"]),
    ({"basal_area_m2_ha": 1.9 * 0.1257}, ["basal_area_m2_ha does not match"]),
])
def test_other_units_are_warned(tmp_path, changes, expected):
    """Stems and basal area per 0.1257 ha patch, DBH in mm, basal area per patch."""
    report, _ = check_submission(write_submission(tmp_path, "XY1", stand(**changes)))
    assert not report.errors
    assert len(report.warnings) == len(expected)
    assert all(warnings_with(report, e) for e in expected)


def test_negative_values_and_min_above_max_are_warned(tmp_path):
    report, _ = check_submission(write_submission(tmp_path, "XY1", stand(dbh_min_cm=30, mortality_stems_ha=-2)))
    assert not report.errors
    assert warnings_with(report, "cannot be negative") == [f"line {i}: mortality_stems_ha -2" for i in range(27, 32)]
    assert warnings_with(report, "dbh_min_cm <= dbh_mean_cm <= dbh_max_cm")[0] == (
        "plot 1, GD, 2022: dbh_min_cm 30, dbh_mean_cm 14.4, dbh_max_cm 21")


def mortality(series):
    """mortality_stems_ha of member 1 for plots 1, 2, ...: one list of five yearly values per plot."""
    return [HEADER, *(f"{plot},GD,{year},mortality_stems_ha,1,{value}"
                      for plot, values in enumerate(series, 1) for year, value in zip(range(2022, 2027), values))]


@pytest.mark.parametrize("series, cumulative", [
    ([[8, 8, 16, 24, 24]] * 5, True),               # stems died since NBI7
    ([[8, 8, 16, 24, 24]] * 4, False),              # too few series to tell
    ([[8, 0, 16, 8, 0]] * 5, False),                # annual
    ([[8, 9, 10, 10, 11]] * 5, False),              # annual, slowly rising
])
def test_cumulative_annual_variables_are_warned(tmp_path, series, cumulative):
    report, _ = check_submission(write_submission(tmp_path, "XY1", mortality(series)))
    assert bool(warnings_with(report, "look cumulative")) == cumulative


def test_values_with_spaces_are_warned_and_read(tmp_path):
    lines = [HEADER, *five_years()[:4], " 1,GD ,2026,basal_area_m2_ha,1, 10.0"]
    report, summary = check_submission(write_submission(tmp_path, "XY1", lines))
    assert not report.errors
    assert warnings_with(report, "spaces around them") == ["line 6: ' 1', 'GD ', ' 10.0'"]
    assert "5 plot × species × year × variable values" in summary


def test_progress_lines(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(checker, "PROGRESS_EVERY", 2)
    check_submission(write_submission(tmp_path, "XY1", [HEADER, *five_years()]))
    assert capsys.readouterr().err == "    2 rows read\n    4 rows read\n"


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
