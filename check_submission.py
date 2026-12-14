#############################################################################
######  Check a submission against the file format of the challenge    ######
#############################################################################
#
# The format is defined in README.md ("3. File format"). Needs Python 3 only
# (no other package). Run from the root of the repository:
#
#   python check_submission.py example_submission/AB1.csv.gz
#   python check_submission.py example_submission/          # every <model_id>.csv.gz in the folder
#   python check_submission.py submission.zip               # every <model_id>.csv.gz in the zip
#   python check_submission.py <folder> --forecast-table nbi_forecast.csv
#
# Errors break the format (exit status 1 if any file fails); warnings point at
# likely mistakes, such as other units or cumulative instead of annual values.
# With --forecast-table, plot ids and species codes are also checked against
# nbi_forecast.csv: plots must have NBI7 rows, species codes must occur in it.
# Years, members and the plausibility of the values are checked only once every
# row is valid, so that one wrong value is not reported again as a missing year
# or member.
#

import argparse
import csv
import difflib
import gzip
import math
import statistics
import sys
import tempfile
import zipfile
from collections import Counter
from functools import lru_cache, reduce
from operator import itemgetter, or_
from pathlib import Path

COLUMNS = ["plot_id", "species_code", "year", "variable", "member", "prediction"]
YEARS = frozenset(range(2022, 2027))  # every year of the NBI8 fieldwork
MAX_MEMBERS = 100
# Names as in nbi_forecast.csv; written out so that this script runs without the dev/ code.
# dev/tests/test_check_submission.py checks that they match dev/nbi/inventory.py.
VARIABLES = [
    "n_stems_ha", "dbh_min_cm", "dbh_mean_cm", "dbh_max_cm", "basal_area_m2_ha",
    "volume_growth_m3_ha_yr", "dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm",
    "recruitment_stems_ha", "harvest_stems_ha", "mortality_stems_ha",
]
REFERENCE_SURVEY = "NBI7"
MAX_LISTED = 5  # examples shown per kind of problem
YEAR_BIT = {year: 1 << i for i, year in enumerate(sorted(YEARS))}  # the bit of each year in a member's byte
YEAR_INDEX = {year: i for i, year in enumerate(sorted(YEARS))}
ALL_YEARS = sum(YEAR_BIT.values())
GIVEN = bytes([0] + [1] * 255)  # bytearray.translate table: 1 if a member gives any year, else 0
PROGRESS_EVERY = 5_000_000  # rows between two progress lines (all plots with 100 members: about 50 million rows)
BadGzipFile = getattr(gzip, "BadGzipFile", OSError)  # Python 3.8+; before, gzip raises OSError

# Variable names that are other quantities (dbh_increment_cm, ingrowth_stems_ha), in the words of the README.
SYNONYMS = {"increment": "growth", "ingrowth": "recruitment"}

# Plausibility (warnings), on the values of member 1.
NON_NEGATIVE = {"n_stems_ha", "dbh_min_cm", "dbh_mean_cm", "dbh_max_cm", "basal_area_m2_ha",
                "recruitment_stems_ha", "harvest_stems_ha", "mortality_stems_ha"}
MIN_MEAN_MAX = [("dbh_min_cm", "dbh_mean_cm", "dbh_max_cm"),
                ("dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm")]
# Medians of the NBI7 rows of nbi_forecast.csv. The medians of single species lie at 0.4-3.1 times these;
# stems per 0.1257 ha patch give 0.13 times, DBH in mm 10 times.
NBI7_MEDIAN = {"n_stems_ha": 111.0, "dbh_mean_cm": 14.4}
MEDIAN_RANGE = (0.25, 5)
# basal_area_m2_ha / (n_stems_ha x pi/4 x dbh_mean_cm^2) is (quadratic mean DBH / mean DBH)^2: 1.0-3.2 in the
# NBI7 rows, median 1.03 (1.00-1.10 by species). Basal area per patch gives 0.13, DBH in mm 0.01.
BASAL_AREA_RATIO = (0.5, 3)
# README section 3: for year Y, these are annual values for year Y alone.
ANNUAL = ["dbh_growth_min_cm", "dbh_growth_mean_cm", "dbh_growth_max_cm",
          "recruitment_stems_ha", "harvest_stems_ha", "mortality_stems_ha"]
CUMULATIVE_SHARE = 0.8  # warn if this share of the varying series of an annual variable looks cumulative,
MIN_SERIES = 5          # out of at least this many
MIN_DESCRIPTION = 100   # characters: catches placeholders such as "TODO"


def model_files(submission):
    """<model_id>.csv.gz → (model_id, description file); model_id is '' if the name is wrong."""
    path = Path(submission)
    model_id = path.name[: -len(".csv.gz")] if path.name.endswith(".csv.gz") else ""
    return model_id, path.with_name(f"{model_id}_description.txt")


@lru_cache(maxsize=4)  # read once for all submissions (functools.cache needs Python 3.9)
def load_reference(forecast_table):
    """Plot ids with NBI7 rows and all species codes of nbi_forecast.csv. ValueError if it is another file."""
    plots, species = set(), set()
    try:
        with open(forecast_table, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            missing = [c for c in ("plot_id", "survey", "species_code") if c not in (reader.fieldnames or [])]
            if missing:
                raise ValueError(f"no column {', '.join(missing)}: give nbi_forecast.csv")
            for row in reader:
                species.add(row["species_code"])
                if row["survey"] == REFERENCE_SURVEY:
                    plots.add(row["plot_id"])
    except UnicodeDecodeError:
        raise ValueError("not a CSV text file (compressed?): give nbi_forecast.csv as unpacked from the "
                         "Zenodo archive") from None
    return frozenset(plots), frozenset(species)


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


def shorten(text, width=100):
    return text if len(text) <= width else text[: width - 4] + " ..."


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
    """' (did you mean basal_area_m2_ha?)' for a misspelled variable name, else ''. Strict, so that another
    quantity (volume_m3_ha, height_mean_m) is not taken for one of the twelve."""
    key = name.lower()
    for word, replacement in SYNONYMS.items():
        key = key.replace(word, replacement)
    matches = difflib.get_close_matches(key, VARIABLES, n=3, cutoff=0.75)
    if not matches:
        return ""
    listed = matches[0] if len(matches) == 1 else f"{', '.join(matches[:-1])} or {matches[-1]}"
    return f" (did you mean {listed}?)"


def header_problem(header):
    """What is wrong with the header, in words a participant can act on."""
    found = ",".join(header)
    if header and header[0].startswith("\ufeff"):
        return ("the file starts with an invisible byte order mark (BOM), as Excel's 'CSV UTF-8' writes: "
                "save it as UTF-8 without BOM")
    if len(header) == 1 and (";" in found or "\t" in found):
        separator = "';'" if ";" in found else "tabs"
        return f"the columns are separated by {separator}: separate them by ',' and write decimals with a point"
    if len(header) > 1 and not header[-1].strip() and all(c.strip() for c in header[:-1]):
        return "every line ends with a comma: remove the comma at the end of the lines"
    if any(not c.strip() or c.startswith("Unnamed") for c in header):
        return ("a column has no name, probably the row index: write the file without it "
                "(pandas: index=False; R: row.names = FALSE)")
    if sorted(c.strip() for c in header) == sorted(COLUMNS):
        return ("the column names have spaces around them, as when the columns are separated by ', ': "
                "separate them by ',' alone")
    if any(c in VARIABLES for c in header):
        return ("one column per variable (wide format, like nbi_forecast.csv): write one row per variable "
                "instead, with its name in the column 'variable' (long format)")
    missing = [c for c in COLUMNS if c not in header]
    unexpected = [repr(c) for c in header if c not in COLUMNS]
    return shorten("; ".join([f"found {found}"]
                             + ([f"missing {', '.join(missing)}"] if missing else [])
                             + ([f"not expected {', '.join(unexpected)}"] if unexpected else [])), 300)


def not_gzip_problem(submission):
    """Why the file cannot be read as gzip, and how to write it."""
    path = Path(submission)
    with open(path, "rb") as f:
        start = f.read(4)
    what = "it is a ZIP archive" if start.startswith(b"PK") else "it is not compressed"
    name = path.name if path.name.endswith(".csv.gz") else "<model_id>.csv.gz"
    return (f"{what}: compress the CSV with gzip, e.g. pandas: df.to_csv('{name}', index=False); "
            f"R: readr::write_csv(df, '{name}'); terminal: gzip {name[: -len('.gz')]}")


def content_problem(start, submission):
    """What the decompressed file is if clearly not a CSV (compressed twice, a tar archive), else ''."""
    if start[:2] == b"\x1f\x8b":
        return ("it is compressed twice: compress the CSV once (pandas and readr compress a file named "
                ".csv.gz by themselves: do not compress the result again)")
    if start[257:262] == b"ustar":
        name = Path(submission).name
        csv_name = name[: -len(".gz")] if name.endswith(".csv.gz") else "<model_id>.csv"
        return f"it is a tar archive (as tar -czf writes): compress the CSV alone, e.g. terminal: gzip {csv_name}"
    return ""


def check_description(description, report):
    """The description file exists, is UTF-8 text and is not empty (or very short)."""
    if not description.is_file():
        model_id = description.name[: -len("_description.txt")].lower()
        others = sorted(p.name for p in description.parent.iterdir()
                        if p.name.lower().startswith(model_id) and p.name != description.name
                        and not p.name.lower().endswith((".csv.gz", ".csv")))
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
    length = len(text.strip())
    if not length:
        report.error("description file is empty", description.name)
    elif length < MIN_DESCRIPTION:
        report.warn("description file is very short: README section 3 asks for the model, how it was "
                    "initialised, how the members were generated and the species mapping",
                    f"{description.name}: {length} characters")


def check_rows(reader, header, report, plots=None, species=None):
    """Check the rows of a csv.reader whose header has been read. Return the valid rows as
    {(plot, species, variable): bytearray}, whose byte m - 1 has the bits (YEAR_BIT) of the years member m
    gives; the values of member 1 as {(plot, species, variable): [value of each year, or None]}; the number
    of rows; and the number of rows with errors."""
    pick = itemgetter(*(header.index(c) for c in COLUMNS))  # the fields in the order of COLUMNS
    series, first = {}, {}
    n_rows = n_invalid = 0
    for fields in reader:
        if not fields:
            continue  # a blank line
        n_rows += 1
        line = reader.line_num
        if not n_rows % PROGRESS_EVERY:
            print(f"    {n_rows:,} rows read", file=sys.stderr, flush=True)
        if len(fields) != len(COLUMNS):
            report.error(f"rows with more or fewer than {len(COLUMNS)} values (a decimal comma, as in 5,96, "
                         "adds a value: write decimals with a point)", f"line {line}: {shorten(','.join(fields))}")
            n_invalid += 1
            continue
        raw = pick(fields)
        texts = tuple(map(str.strip, raw))
        if "" in texts:
            report.error("empty values: every row needs a value in all six columns "
                         "(missing values written as empty, as pandas does for NaN, are not allowed)",
                         f"line {line}: {', '.join(c for c, text in zip(COLUMNS, texts) if not text)}")
            n_invalid += 1
            continue
        if texts != raw:
            report.warn("values with spaces around them: write them without spaces (the scoring may not "
                        "remove them)", f"line {line}: {', '.join(repr(t) for t in raw if t != t.strip())}")
        plot, sp, year_text, var, member_text, prediction_text = texts
        year, member = parse_int(year_text), parse_int(member_text)
        try:
            prediction = float(prediction_text)
        except ValueError:
            prediction = None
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
            problems.append(("year is not an integer", integer_example(line, year_text)))
        elif year not in YEARS:
            problems.append(("year outside 2022-2026", f"line {line}: {year}"))
        if var not in VARIABLES:
            problems.append((("unknown variable: only the 12 variables of README section 3 are scored (upper "
                              "and lower case matter); leave out any other"),
                             f"line {line}: {var}{closest_variable(var)}"))
        if member is None:
            problems.append(("member is not an integer", integer_example(line, member_text)))
        elif member < 1:
            problems.append(("member below 1 (members are numbered from 1 to N)", f"line {line}: {member}"))
        elif member > MAX_MEMBERS:
            problems.append((f"member above {MAX_MEMBERS} (at most {MAX_MEMBERS} members)", f"line {line}: {member}"))
        if prediction is None and "," in prediction_text:
            problems.append(("prediction with a comma: write decimals with a point and no thousands separator",
                             f"line {line}: {prediction_text}"))
        elif prediction is None or not math.isfinite(prediction):
            problems.append(("prediction is not a finite number (NA, NaN and Inf are not allowed: leave such rows out)",
                             f"line {line}: {prediction_text}"))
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
        if prediction < 0 and var in NON_NEGATIVE:
            report.warn("negative values of a variable that cannot be negative (stems, DBH, basal area, "
                        "recruitment, harvest, mortality)", f"line {line}: {var} {prediction_text}")
        if member == 1:
            values = first.get(key)
            if values is None:
                values = first[key] = [None] * len(YEARS)
            values[YEAR_INDEX[year]] = prediction
    return series, first, n_rows, n_invalid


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


def check_values(first, report):
    """Warnings on the values of member 1: min <= mean <= max; basal area against stems and DBH; medians
    against those of NBI7 (units); annual variables that look cumulative."""
    ratios = []  # basal_area_m2_ha / (n_stems_ha x pi/4 x dbh_mean_cm^2) of each plot, species and year
    for plot, sp in dict.fromkeys((plot, sp) for plot, sp, _ in first):  # in the order of the file
        for year, i in YEAR_INDEX.items():
            given = {}
            for var in VARIABLES:
                values = first.get((plot, sp, var))
                if values is not None and values[i] is not None:
                    given[var] = values[i]
            for triple in MIN_MEAN_MAX:
                ordered = [(var, given[var]) for var in triple if var in given]
                if [x for _, x in ordered] != sorted(x for _, x in ordered):
                    report.warn(f"{' <= '.join(triple)} does not hold (member 1)",
                                f"plot {plot}, {sp}, {year}: " + ", ".join(f"{var} {x:g}" for var, x in ordered))
            n, basal_area, dbh = (given.get(v) for v in ("n_stems_ha", "basal_area_m2_ha", "dbh_mean_cm"))
            if None not in (n, basal_area, dbh) and n > 0 and dbh > 0:
                ratios.append(basal_area / (n * math.pi / 4 * (dbh / 100) ** 2))
    low, high = BASAL_AREA_RATIO
    if ratios and not low <= statistics.median(ratios) <= high:
        report.warn("basal_area_m2_ha does not match n_stems_ha and dbh_mean_cm: check the units "
                    "(basal area and stems per ha, DBH in cm)",
                    f"basal_area_m2_ha / (n_stems_ha x pi/4 x dbh_mean_cm^2) has the median "
                    f"{statistics.median(ratios):.3g} (member 1); {low:g} to {high:g} expected")
    by_variable = {}
    for (plot, sp, var), values in first.items():
        by_variable.setdefault(var, []).append(values)
    low, high = MEDIAN_RANGE
    for var, reference in NBI7_MEDIAN.items():
        xs = [x for values in by_variable.get(var, []) for x in values if x is not None]
        if xs and not low <= statistics.median(xs) / reference <= high:
            median = statistics.median(xs)
            report.warn("values far from those of NBI7: check the units (those of nbi_forecast.csv: "
                        "per ha, DBH in cm)", f"{var}: median {median:.3g} (member 1), "
                        f"{median / reference:.2g} times the median of the NBI7 rows ({reference:g})")
    for var in ANNUAL:
        varying = [xs for xs in by_variable.get(var, []) if None not in xs and len(set(xs)) > 1]
        rising = [xs for xs in varying if all(a <= b for a, b in zip(xs, xs[1:])) and xs[-1] >= 1.5 * xs[0]]
        if len(varying) >= MIN_SERIES and len(rising) >= CUMULATIVE_SHARE * len(varying):
            report.warn("annual variables look cumulative: for year Y, give the value of year Y alone, "
                        "not the sum since NBI7 (README section 3)",
                        f"{var}: {len(rising)} of {len(varying)} series (member 1) never decrease and end "
                        "at 1.5 times their 2022 value or more")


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
        with gzip.open(submission, "rb") as f:
            problem = content_problem(f.read(512), submission)
        if problem:
            report.error("the file is not a gzip-compressed CSV", problem)
            return report, ""
        with gzip.open(submission, "rt", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            if sorted(header) != sorted(COLUMNS):
                report.error("columns are not " + ",".join(COLUMNS), header_problem(header))
                return report, ""
            series, first, n_rows, n_invalid = check_rows(reader, header, report, plots, species)
    except BadGzipFile:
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
                    "years, members and the plausibility of the values are checked once every row is valid")
    else:
        n = check_members(series, report)
        check_values(first, report)
    if not series:
        return report, ""
    # The years of a series given by any member: the OR of its bytes.
    n_values = sum(bin(reduce(or_, set(years))).count("1") for years in series.values())
    covered = f" of {len(plots):,}" if plots is not None else ""
    summary = (f"{model_id or Path(submission).name}: {n_values:,} plot × species × year × variable "
               f"values, {n} member(s), {len({k[0] for k in series}):,}{covered} plots, "
               f"{len({k[1] for k in series})} species, {len({k[2] for k in series})} variables")
    return report, summary


def unzip(archive, workdir):
    """The *.csv.gz files of a zip archive, extracted into a new folder of workdir, as (file, label),
    and a problem, or ''."""
    target = Path(tempfile.mkdtemp(dir=workdir))
    try:
        with zipfile.ZipFile(archive) as z:
            z.extractall(target)
    except (zipfile.BadZipFile, OSError) as e:
        return [], f"cannot open {archive} as a zip archive: {e}"
    inside = sorted(p for p in target.rglob("*")
                    if p.is_file() and "__MACOSX" not in p.parts and not p.name.startswith("._"))
    found = [(p, f"{archive}/{p.relative_to(target).as_posix()}") for p in inside if p.name.endswith(".csv.gz")]
    if not found:
        names = [p.relative_to(target).as_posix() for p in inside]
        listed = ", ".join(names[:10]) + (" ..." if len(names) > 10 else "") if names else "no file"
        return [], f"no <model_id>.csv.gz file in {archive} (found {listed})"
    return found, ""


def find_submissions(paths, workdir):
    """Files as given; each folder → its *.csv.gz files, sorted; each .zip → the *.csv.gz files in it,
    extracted into workdir. Returns ([(file, label)], problems, notes)."""
    files, problems, notes = [], [], []
    for path in map(Path, paths):
        if path.is_dir():
            found = sorted(path.glob("*.csv.gz"))
            files += [(f, str(f)) for f in found]
            skipped = sorted(p.name for p in path.iterdir() if p.is_file() and p not in found
                             and p.name.lower().endswith((".csv", ".zip", ".gz")))
            if skipped:
                notes.append(f"not checked in {path}: {', '.join(skipped)} (only <model_id>.csv.gz files are "
                             "checked: compress a CSV with gzip; give a .zip itself to check the files in it)")
            if not found:
                problems.append(f"no *.csv.gz file in folder {path}")
        elif path.is_file() and path.suffix.lower() == ".zip":
            found, problem = unzip(path, workdir)
            files += found
            if problem:
                problems.append(problem)
        elif path.is_file():
            files.append((path, str(path)))
        else:
            problems.append(f"no such file or folder: {path}")
    return files, problems, notes


def main():
    parser = argparse.ArgumentParser(description="Check forecast-challenge submissions.")
    parser.add_argument("submission", nargs="+",
                        help="<model_id>.csv.gz (its description file must be next to it), a folder: every "
                             "*.csv.gz in it is checked, or a .zip: every *.csv.gz in it is checked")
    parser.add_argument("--forecast-table", help="nbi_forecast.csv, to check plot ids and species codes")
    args = parser.parse_args()
    if args.forecast_table:
        try:
            load_reference(args.forecast_table)
        except (OSError, ValueError, csv.Error) as e:
            parser.error(f"--forecast-table {args.forecast_table}: {e}")
    with tempfile.TemporaryDirectory() as workdir:
        files, problems, notes = find_submissions(args.submission, workdir)
        for problem in problems:
            print(f"ERROR: {problem}")
        for note in notes:
            print(f"NOTE: {note}")
        failed = []
        for submission, label in files:
            print(f"== {label}", flush=True)
            report, summary = check_submission(submission, args.forecast_table)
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
