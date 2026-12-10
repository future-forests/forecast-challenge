#############################################################################
######  Check a submission against the file format of the challenge    ######
#############################################################################
#
# The format is defined in README.md ("4. File format"). Needs Python 3 only
# (no other package). Run from the root of the repository:
#
#   python check_submission.py example_submission/AB1.csv.gz
#   python check_submission.py example_submission/          # every <model_id>.csv.gz in the folder
#   python check_submission.py <folder> --forecast-table nbi_forecast.csv
#
# Errors break the format (exit status 1 if any file fails); warnings point at
# likely mistakes. With --forecast-table, plot ids and species codes are also
# checked against nbi_forecast.csv: plots must have NBI7 rows, species codes
# must occur in it.
#

import argparse
import csv
import gzip
import math
import sys
from collections import defaultdict
from pathlib import Path

COLUMNS = ["plot_id", "species_code", "year", "variable", "member", "prediction"]
YEARS = frozenset(range(2022, 2027))  # every year of the NBI8 fieldwork
# Names as in nbi_forecast.csv; written out so that this script runs without the dev/ code.
# dev/tests/test_check_submission.py checks that they match dev/nbi/inventory.py.
VARIABLES = [
    "n_stems_patch", "dbh_min_cm", "dbh_mean_cm", "dbh_max_cm", "basal_area_m2_ha",
    "volume_growth_m3_ha_yr", "dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm",
    "recruitment_stems_ha", "harvest_stems_patch", "mortality_stems_patch",
]
REFERENCE_SURVEY = "NBI7"
MAX_LISTED = 5  # examples shown per kind of problem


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
    def __init__(self):
        self.errors = defaultdict(list)
        self.warnings = defaultdict(list)

    def error(self, kind, example=""):
        self.errors[kind].append(example)

    def warn(self, kind, example=""):
        self.warnings[kind].append(example)

    def print(self):
        for label, found in (("ERROR", self.errors), ("WARNING", self.warnings)):
            for kind, examples in found.items():
                shown = [e for e in examples[:MAX_LISTED] if e]
                more = f" (+{len(examples) - MAX_LISTED} more)" if len(examples) > MAX_LISTED else ""
                print(f"{label}: {kind}" + (f": {'; '.join(shown)}{more}" if shown else ""))


def parse_int(text):
    try:
        return int(text)
    except ValueError:
        return None


def check_rows(rows, report, plots=None, species=None):
    """Check the rows (dicts of text); return {(plot, species, year, variable): set of members}."""
    members_of = defaultdict(set)
    for line, row in enumerate(rows, start=2):  # line 1 is the header
        empty = [c for c in COLUMNS if not (row.get(c) or "").strip()]
        if empty:
            report.error("empty values", f"line {line}: {', '.join(empty)}")
            continue
        plot, sp, var = row["plot_id"].strip(), row["species_code"].strip(), row["variable"].strip()
        year, member = parse_int(row["year"]), parse_int(row["member"])
        try:
            prediction = float(row["prediction"])
        except ValueError:
            prediction = math.nan
        if parse_int(plot) is None:
            report.error("plot_id is not an integer", f"line {line}: {plot}")
        elif plots is not None and plot not in plots:
            report.error(f"plot_id without {REFERENCE_SURVEY} rows in nbi_forecast.csv", f"line {line}: {plot}")
        if species is not None and sp not in species:
            report.error("species_code not in nbi_forecast.csv", f"line {line}: {sp}")
        if year not in YEARS:
            report.error("year outside 2022-2026", f"line {line}: {row['year']}")
        if var not in VARIABLES:
            report.error("unknown variable", f"line {line}: {var}")
        if member is None or member < 1:
            report.error("member is not an integer >= 1", f"line {line}: {row['member']}")
        if not math.isfinite(prediction):
            report.error("prediction is not a finite number", f"line {line}: {row['prediction']}")
        key = (plot, sp, year, var)
        if member in members_of[key]:
            report.error("duplicate row", f"line {line}: {', '.join(map(str, key))}, member {member}")
        members_of[key].add(member)
    return members_of


def check_members(members_of, report):
    """Members run from 1 to N; every member gives every year; each member is a complete run."""
    all_members = set().union(*members_of.values())
    n = max((m for m in all_members if m is not None), default=0)
    missing = sorted(set(range(1, n + 1)) - all_members)
    if missing:
        report.error(f"members do not run from 1 to N = {n}", f"missing {missing[:MAX_LISTED]}")
    years_of = defaultdict(set)
    for (plot, sp, year, var), members in members_of.items():
        for m in members:
            years_of[(plot, sp, var, m)].add(year)
    for (plot, sp, var, m), years in sorted(years_of.items(), key=lambda kv: str(kv[0])):
        if years != YEARS:
            gaps = sorted(YEARS - years)
            report.error("not every year 2022-2026 is given", f"{plot}, {sp}, {var}, member {m}: missing {gaps}")
    for key, members in sorted(members_of.items(), key=lambda kv: str(kv[0])):
        if len(members) != n:
            report.warn(f"rows without all {n} members (each member should be a complete run)",
                        f"{', '.join(map(str, key))}: {len(members)} members")
    return n


def check_submission(submission, forecast_table=None):
    """Check one submission file; return (Report, summary text)."""
    report = Report()
    model_id, description = model_files(submission)
    if not model_id:
        report.error("file name is not <model_id>.csv.gz", Path(submission).name)
    else:
        if len(model_id) != 3:
            report.error("model_id is not three characters", model_id)
        if not description.is_file():
            report.error("description file missing", description.name)
        elif not description.read_text(encoding="utf-8").strip():
            report.error("description file is empty", description.name)

    plots = species = None
    if forecast_table:
        plots, species = load_reference(forecast_table)
    try:
        with gzip.open(submission, "rt", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            header = reader.fieldnames or []
            if sorted(header) != sorted(COLUMNS):
                report.error("columns are not " + ",".join(COLUMNS), ",".join(header))
                return report, ""
            members_of = check_rows(reader, report, plots, species)
    except (OSError, EOFError, UnicodeDecodeError, csv.Error) as e:
        report.error("cannot read the file as gzip-compressed UTF-8 CSV", str(e))
        return report, ""

    if not members_of:
        report.error("no rows")
    n = check_members(members_of, report)
    plot_ids = {k[0] for k in members_of}
    covered = f" of {len(plots):,}" if plots is not None else ""
    summary = (f"{model_id or Path(submission).name}: {len(members_of):,} plot × species × year × variable "
               f"values, {n} member(s), {len(plot_ids):,}{covered} plots, "
               f"{len({k[1] for k in members_of})} species, {len({k[3] for k in members_of})} variables")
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
