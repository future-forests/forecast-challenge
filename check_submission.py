#############################################################################
######  Check a submission against the file format of the challenge    ######
#############################################################################
#
# The format is defined in README.md ("3. File format"). Needs Python 3 only
# (no other package). Run from the root of the repository:
#
#   python check_submission.py example_submission/AB1.csv.gz
#   python check_submission.py example_submission/          # every <model_id>.csv.gz in the folder
#   python check_submission.py <folder> --forecast-table nbi_forecast.csv
#
# Errors break the format (exit status 1 if any file fails); warnings point at
# likely mistakes. With --forecast-table, plot ids and species codes are also
# checked against nbi_forecast.csv: plots must have NBI7 rows, species codes
# must occur in it. Years and members are checked only once every row is valid,
# so that one wrong value is not reported again as a missing year or member.
#

import argparse
import csv
import difflib
import gzip
import math
import sys
from collections import Counter
from functools import lru_cache, reduce
from operator import or_
from pathlib import Path

COLUMNS = ["plot_id", "species_code", "year", "variable", "member", "prediction"]
YEARS = frozenset(range(2022, 2027))  # every year of the NBI8 fieldwork
MAX_MEMBERS = 100
# Names as in nbi_forecast.csv; written out so that this script runs without the dev/ code.
# dev/tests/test_check_submission.py checks that they match dev/nbi/inventory.py.
VARIABLES = [
    "n_stems_patch", "dbh_min_cm", "dbh_mean_cm", "dbh_max_cm", "basal_area_m2_ha",
    "volume_growth_m3_ha_yr", "dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm",
    "recruitment_stems_ha", "harvest_stems_patch", "mortality_stems_patch",
]
REFERENCE_SURVEY = "NBI7"
MAX_LISTED = 5  # examples shown per kind of problem
YEAR_BIT = {year: 1 << i for i, year in enumerate(sorted(YEARS))}  # the bit of each year in a member's byte
ALL_YEARS = sum(YEAR_BIT.values())
GIVEN = bytes([0] + [1] * 255)  # bytearray.translate table: 1 if a member gives any year, else 0


def model_files(submission):
    """<model_id>.csv.gz → (model_id, description file); model_id is '' if the name is wrong."""
    path = Path(submission)
    model_id = path.name[: -len(".csv.gz")] if path.name.endswith(".csv.gz") else ""
    return model_id, path.with_name(f"{model_id}_description.txt")


def load_reference(forecast_table):
    """Plot ids with NBI7 rows and all species codes of nbi_forecast.csv."""
    plots, species = set(), set()
    with open(forecast_table, newline="") as f:
        for row in csv.DictReader(f):
            species.add(row["species_code"])
            if row["survey"] == REFERENCE_SURVEY:
                plots.add(row["plot_id"])
    return plots, species


class Report:
    """Errors and warnings by kind: the first MAX_LISTED examples, and how often each kind occurred."""

    def __init__(self):
        self.errors, self.warnings = {}, {}
        self.counts = Counter()
        self.notes = []

    def _add(self, found, kind, example):
        examples = found.setdefault(kind, [])
        if len(examples) < MAX_LISTED:
            examples.append(example)
        self.counts[kind] += 1

    def error(self, kind, example=""):
        self._add(self.errors, kind, example)

    def warn(self, kind, example=""):
        self._add(self.warnings, kind, example)

    def note(self, text):
        self.notes.append(text)

    def print(self):
        for label, found in (("ERROR", self.errors), ("WARNING", self.warnings)):
            for kind, examples in found.items():
                print(f"{label}: {kind}")
                for example in examples:
                    if example:
                        print(f"    {example}")
                if self.counts[kind] > len(examples):
                    print(f"    ... and {self.counts[kind] - len(examples):,} more")
        for text in self.notes:
            print(f"NOTE: {text}")


def parse_int(text):
    try:
        return int(text)
    except ValueError:
        return None


def integer_example(line, text):
    """'line 2: 2022.0 (write 2022)': pandas writes integers as decimals when a column has gaps."""
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    hint = f" (write {int(number)})" if number.is_integer() else ""
    return f"line {line}: {text}{hint}"


@lru_cache(maxsize=256)
def closest_variable(name):
    """' (did you mean basal_area_m2_ha?)' for a misspelled variable name, else ''."""
    match = difflib.get_close_matches(name, VARIABLES, n=1)
    return f" (did you mean {match[0]}?)" if match else ""


def header_problem(header):
    """What is wrong with the header, in words a participant can act on."""
    found = ",".join(header)
    if header and header[0].startswith("\ufeff"):
        return ("the file starts with an invisible byte order mark (BOM), as Excel's 'CSV UTF-8' writes: "
                "save it as UTF-8 without BOM")
    if len(header) == 1 and (";" in found or "\t" in found):
        separator = "';'" if ";" in found else "tabs"
        return f"the columns are separated by {separator}: separate them by ',' and write decimals with a point"
    if any(not c.strip() or c.startswith("Unnamed") for c in header):
        return ("a column has no name, probably the row index: write the file without it "
                "(pandas: index=False; R: row.names = FALSE)")
    if any(c in VARIABLES for c in header):
        return ("one column per variable (wide format, like nbi_forecast.csv): write one row per variable "
                "instead, with its name in the column 'variable' (long format)")
    missing = [c for c in COLUMNS if c not in header]
    unexpected = [repr(c) for c in header if c not in COLUMNS]
    return "; ".join([f"found {found}"]
                     + ([f"missing {', '.join(missing)}"] if missing else [])
                     + ([f"not expected {', '.join(unexpected)}"] if unexpected else []))


def not_gzip_problem(submission):
    """Why the file cannot be read as gzip, and how to write it."""
    path = Path(submission)
    with open(path, "rb") as f:
        start = f.read(4)
    what = "it is a ZIP archive" if start.startswith(b"PK") else "it is not compressed"
    name = path.name if path.name.endswith(".csv.gz") else "<model_id>.csv.gz"
    return (f"{what}: compress the CSV with gzip, e.g. pandas: df.to_csv('{name}', index=False); "
            f"R: readr::write_csv(df, '{name}'); terminal: gzip {name[: -len('.gz')]}")


def check_description(description, report):
    """The description file exists, is UTF-8 text and is not empty."""
    if not description.is_file():
        others = sorted(p.name for p in description.parent.iterdir()
                        if p.name.lower().startswith(description.stem.lower()) and p.name != description.name)
        found = f" (found {', '.join(others)}: it must be a plain-text file named exactly so)" if others else ""
        report.error("description file missing", description.name + found)
        return
    raw = description.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            where = "the file is saved as UTF-16 ('Unicode' in Notepad and Word)"
        else:
            line = raw[: e.start].count(b"\n") + 1
            where = (f"line {line} has a character saved in another encoding, "
                     "probably an accented letter such as é or ü saved as Windows-1252")
        report.error("description file is not UTF-8 text: save it again as plain text with encoding UTF-8 "
                     "(in most editors: Save as > Encoding > UTF-8)", f"{description.name}: {where}")
        return
    if not text.strip():
        report.error("description file is empty", description.name)


def check_rows(rows, report, plots=None, species=None):
    """Check the rows (dicts of text). Return the valid rows as {(plot, species, variable): bytearray},
    whose byte m - 1 has the bits (YEAR_BIT) of the years member m gives, the number of rows, and the
    number of rows with errors."""
    series = {}
    n_rows = n_invalid = 0
    for line, row in enumerate(rows, start=2):  # line 1 is the header
        n_rows += 1
        empty = [c for c in COLUMNS if not (row.get(c) or "").strip()]
        if empty:
            report.error("empty values: every row needs a value in all six columns "
                         "(missing values written as empty, as pandas does for NaN, are not allowed)",
                         f"line {line}: {', '.join(empty)}")
            n_invalid += 1
            continue
        plot, sp, var = row["plot_id"].strip(), row["species_code"].strip(), row["variable"].strip()
        year, member = parse_int(row["year"]), parse_int(row["member"])
        try:
            prediction = float(row["prediction"])
        except ValueError:
            prediction = math.nan
        problems = []  # (kind, example)
        if parse_int(plot) is None:
            problems.append(("plot_id is not an integer", integer_example(line, plot)))
        elif plots is not None and plot not in plots:
            problems.append((f"plot_id without {REFERENCE_SURVEY} rows in nbi_forecast.csv", f"line {line}: {plot}"))
        if species is not None and sp not in species:
            hint = f" (did you mean {sp.upper()}?)" if sp.upper() in species else ""
            problems.append(("species_code not in nbi_forecast.csv (codes and names: species_codes.csv)",
                             f"line {line}: {sp}{hint}"))
        if year is None:
            problems.append(("year is not an integer", integer_example(line, row["year"])))
        elif year not in YEARS:
            problems.append(("year outside 2022-2026", f"line {line}: {year}"))
        if var not in VARIABLES:
            problems.append(("unknown variable (the names of README section 3; upper and lower case matter)",
                             f"line {line}: {var}{closest_variable(var)}"))
        if member is None:
            problems.append(("member is not an integer", integer_example(line, row["member"])))
        elif member < 1:
            problems.append(("member below 1 (members are numbered from 1 to N)", f"line {line}: {member}"))
        elif member > MAX_MEMBERS:
            problems.append((f"member above {MAX_MEMBERS} (at most {MAX_MEMBERS} members)", f"line {line}: {member}"))
        if not math.isfinite(prediction):
            problems.append(("prediction is not a finite number (NA, NaN and Inf are not allowed)",
                             f"line {line}: {row['prediction']}"))
        if problems:
            for kind, example in problems:
                report.error(kind, example)
            n_invalid += 1
            continue
        key = (plot, sp, var)
        years = series.get(key)
        if years is None:
            years = series[key] = bytearray(MAX_MEMBERS)
        if years[member - 1] & YEAR_BIT[year]:
            report.error("duplicate rows: the same plot_id, species_code, year, variable and member twice "
                         "(if several of your model's species map to one species_code, combine them into one row)",
                         f"line {line}: plot {plot}, {sp}, {year}, {var}, member {member}")
        years[member - 1] |= YEAR_BIT[year]
    return series, n_rows, n_invalid


def count_members(series):
    """N, the highest member that gives any series, and the members 1..N that give none."""
    given = 0
    for years in series.values():
        given |= int.from_bytes(years.translate(GIVEN), "little")
    flags = given.to_bytes(MAX_MEMBERS, "little")
    n = len(flags.rstrip(b"\0"))
    return n, [m for m in range(1, n + 1) if not flags[m - 1]]


def check_members(series, report):
    """Members run from 1 to N; every member gives every year; each member is a complete run."""
    n, missing = count_members(series)
    if missing:
        more = " ..." if len(missing) > MAX_LISTED else ""
        report.error(f"members are not numbered 1 to N = {n} without gaps",
                     f"no member {', '.join(map(str, missing[:MAX_LISTED]))}{more}")
    year_gaps = False
    for (plot, sp, var), years in series.items():
        if set(years) <= {0, ALL_YEARS}:
            continue
        year_gaps = True
        for m, given in enumerate(years, start=1):
            if given and given != ALL_YEARS:
                absent = [str(y) for y, bit in YEAR_BIT.items() if not given & bit]
                report.error("missing years: every plot, species, variable and member needs a value for each "
                             "year 2022-2026", f"plot {plot}, {sp}, {var}, member {m}: no {', '.join(absent)}")
    if not missing and not year_gaps:
        for (plot, sp, var), years in series.items():
            given_by = n - years[:n].count(0)
            if given_by != n:
                report.warn("series not given by every member (each member should be a complete run)",
                            f"plot {plot}, {sp}, {var}: given by {given_by} of {n} members")
    return n


def check_submission(submission, forecast_table=None):
    """Check one submission file; return (Report, summary text)."""
    report = Report()
    model_id, description = model_files(submission)
    if not model_id:
        report.error("file name is not <model_id>.csv.gz", Path(submission).name)
    else:
        if len(model_id) != 3:
            report.error("model_id is not three characters (e.g. IL1.csv.gz)", model_id)
        check_description(description, report)

    plots = species = None
    if forecast_table:
        plots, species = load_reference(forecast_table)
    try:
        with gzip.open(submission, "rt", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            header = reader.fieldnames or []
            if sorted(header) != sorted(COLUMNS):
                report.error("columns are not " + ",".join(COLUMNS), header_problem(header))
                return report, ""
            series, n_rows, n_invalid = check_rows(reader, report, plots, species)
    except gzip.BadGzipFile:
        report.error("the file is not gzip-compressed", not_gzip_problem(submission))
        return report, ""
    except EOFError:
        report.error("the file is cut off (incomplete gzip): write or copy it again")
        return report, ""
    except UnicodeDecodeError as e:
        report.error("the CSV is not UTF-8 text", str(e))
        return report, ""
    except (OSError, csv.Error) as e:
        report.error("cannot read the file as a gzip-compressed CSV", str(e))
        return report, ""

    if not n_rows:
        report.error("no rows")
        return report, ""
    if n_invalid:
        n = count_members(series)[0]
        report.note(f"{n_invalid:,} of {n_rows:,} rows have errors and are not counted in the summary; "
                    "years and members are checked once every row is valid")
    else:
        n = check_members(series, report)
    if not series:
        return report, ""
    # The years of a series given by any member: the OR of its bytes.
    n_values = sum(bin(reduce(or_, set(years))).count("1") for years in series.values())
    covered = f" of {len(plots):,}" if plots is not None else ""
    summary = (f"{model_id or Path(submission).name}: {n_values:,} plot × species × year × variable "
               f"values, {n} member(s), {len({k[0] for k in series}):,}{covered} plots, "
               f"{len({k[1] for k in series})} species, {len({k[2] for k in series})} variables")
    return report, summary


def find_submissions(paths):
    """Files as given; each folder → its *.csv.gz files, sorted. Returns (files, problems)."""
    files, problems = [], []
    for path in map(Path, paths):
        if path.is_dir():
            found = sorted(path.glob("*.csv.gz"))
            if not found:
                problems.append(f"no *.csv.gz file in folder {path}")
            files += found
        elif path.is_file():
            files.append(path)
        else:
            problems.append(f"no such file or folder: {path}")
    return files, problems


def main():
    parser = argparse.ArgumentParser(description="Check forecast-challenge submissions.")
    parser.add_argument("submission", nargs="+",
                        help="<model_id>.csv.gz (its description file must be next to it), "
                             "or a folder: every *.csv.gz in it is checked")
    parser.add_argument("--forecast-table", help="nbi_forecast.csv, to check plot ids and species codes")
    args = parser.parse_args()
    files, problems = find_submissions(args.submission)
    for problem in problems:
        print(f"ERROR: {problem}")
    failed = []
    for submission in files:
        report, summary = check_submission(submission, args.forecast_table)
        print(f"== {submission}")
        if summary:
            print(summary)
        report.print()
        print("OK" if not report.errors else "FAILED")
        if report.errors:
            failed.append(Path(submission).name)
    if len(files) > 1:
        print(f"== {len(files) - len(failed)} of {len(files)} submissions OK"
              + (f"; failed: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed or problems else 0)


if __name__ == "__main__":
    main()
