###############################################################################
######  Download daily AgERA5 v2.0 and monthly ERA5-Land climate for the ######
######  Netherlands from the Copernicus Climate Data Store (CDS)         ######
###############################################################################
#
# Credentials
# -----------
# cdsapi reads the CDS url and API key from ~/.cdsapirc (or the CDSAPI_URL and
# CDSAPI_KEY environment variables); see https://cds.climate.copernicus.eu/how-to-api.
# No credential is read, printed or stored by this script. Accept the licences
# of both datasets once on the CDS website (dataset page → Download → Licence).
#
# What is requested
# -----------------
# Every request covers the fixed box AREA around the Netherlands, never plot
# locations, so no information about the plots leaves this machine.
#
#   AgERA5 v2.0, daily (sis-agrometeorological-indicators), one request per
#   variable and year; delivered as a zip with one NetCDF per day:
#     tas, tasmax, tasmin  2m_temperature, 24-hour mean / maximum / minimum
#     pr                   precipitation_flux
#     pet                  reference_evapotranspiration
#     rsds                 solar_radiation_flux
#     vap                  vapour_pressure, 24-hour mean
#     clt                  cloud_cover, 24-hour mean
#     wind                 10m_wind_speed, 24-hour mean
#   ERA5-Land monthly means (reanalysis-era5-land-monthly-means), one request
#   per variable for the whole period:
#     surface_pressure (sp)                       monthly_averaged_reanalysis:
#                                                 monthly mean
#     surface_thermal_radiation_downwards (strd)  monthly_averaged_reanalysis_by_hour_of_day
#                                                 at 00:00: monthly mean of the
#                                                 daily 00 → 24 UTC accumulation
#   The monthly_averaged_reanalysis of accumulated variables such as strd is
#   wrong for 2022-09 .. 2024-02 and will not be corrected (ECMWF known issue,
#   https://forum.ecmwf.int/t/issue-affecting-era5-land-monthly-averaged-reanalysis-for-the-period-september-2022-to-february-2024/2370).
#   The 00:00 value of the by-hour-of-day product is the daily accumulation; it
#   equals the monthly_averaged_reanalysis in the months that are correct.
#
# Output (gitignored, under data/environment/climate/)
# ------
#   agera5/<name>_<year>_<first month>-<last month>.zip
#   era5_land_monthly/era5land_monthly_<sp|strd>.nc
#
# An AgERA5 file is downloaded again on every run until it holds the last day
# of its last month (AgERA5 lags about 8 days), so an interrupted run can be
# restarted and a later run brings the data up to date. A new file replaces
# the older files of the same variable and year whose months it covers. A
# request with no data yet is skipped, not counted as failed.
# The ERA5-Land files are small and downloaded again on every run, so they
# hold the latest published month. A month is published only after it has ended.
#
# Usage
# -----
#   uv run python download_climate.py                          # 1979-01 .. this month
#   uv run python download_climate.py --start 2020-07 --end 2020-08 \
#       --dir data/environment/climate_test                    # short test period
#

import argparse
import calendar
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import cdsapi

DEFAULT_DIR = Path("data/environment/climate")
FIRST_MONTH = "1979-01"  # first month of AgERA5
WORKERS = 4  # requests queued at the CDS at the same time

# North, West, South, East (degrees). The Netherlands with a margin of at least
# 0.2° so that coastal plots can use the nearest land cell.
AREA = [54.0, 3.0, 50.5, 7.5]

AGERA5 = "sis-agrometeorological-indicators"
AGERA5_VERSION = "2_0"
# name: (CDS variable, CDS statistic or None)
AGERA5_VARIABLES = {
    "tas": ("2m_temperature", "24_hour_mean"),
    "tasmax": ("2m_temperature", "24_hour_maximum"),
    "tasmin": ("2m_temperature", "24_hour_minimum"),
    "pr": ("precipitation_flux", None),
    "pet": ("reference_evapotranspiration", None),
    "rsds": ("solar_radiation_flux", None),
    "vap": ("vapour_pressure", "24_hour_mean"),
    "clt": ("cloud_cover", "24_hour_mean"),
    "wind": ("10m_wind_speed", "24_hour_mean"),
}

ERA5_LAND = "reanalysis-era5-land-monthly-means"
# name: (CDS variable, CDS product type); file era5_land_monthly/era5land_monthly_<name>.nc
ERA5_LAND_VARIABLES = {
    "sp": ("surface_pressure", "monthly_averaged_reanalysis"),
    "strd": ("surface_thermal_radiation_downwards", "monthly_averaged_reanalysis_by_hour_of_day"),
}
ERA5_LAND_DIR = "era5_land_monthly"

DAYS = [f"{d:02d}" for d in range(1, 32)]


# ---- periods ----------------------------------------------------------------
def parse_month(text):
    """'2020-07' → (2020, 7)."""
    y, m = text.split("-")
    return int(y), int(m)


def months_between(start, end):
    """All (year, month) from start to end, inclusive."""
    (y, m), out = start, []
    while (y, m) <= end:
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def year_chunks(months):
    """{year: [months]} of a list of (year, month)."""
    chunks = {}
    for y, m in months:
        chunks.setdefault(y, []).append(m)
    return chunks


# ---- requests ---------------------------------------------------------------
def agera5_request(name, year, months):
    variable, statistic = AGERA5_VARIABLES[name]
    request = {"variable": variable, "year": [str(year)],
               "month": [f"{m:02d}" for m in months], "day": DAYS,
               "version": AGERA5_VERSION, "area": AREA}
    if statistic:
        request["statistic"] = [statistic]
    return request


def era5land_request(name, years, months):
    """Every month of every year (the CDS returns the published ones)."""
    variable, product_type = ERA5_LAND_VARIABLES[name]
    return {"product_type": [product_type], "variable": [variable],
            "year": [str(y) for y in years], "month": [f"{m:02d}" for m in months],
            "time": ["00:00"], "data_format": "netcdf", "download_format": "unarchived",
            "area": AREA}


def agera5_complete(target, year, month):
    """True if the AgERA5 zip exists and holds the last day of the month."""
    if not target.exists():
        return False
    last = date(year, month, calendar.monthrange(year, month)[1])
    with zipfile.ZipFile(target) as z:
        return any(f"_AgERA5_{last:%Y%m%d}_" in n for n in z.namelist())


def remove_covered(target):
    """Delete the other AgERA5 files of the same variable and year whose months target covers."""
    stem, months = target.stem.rsplit("_", 1)
    lo, hi = months.split("-")
    for p in target.parent.glob(f"{stem}_*.zip"):
        first, last = p.stem.rsplit("_", 1)[1].split("-")
        if p != target and lo <= first and last <= hi:
            p.unlink()
            print(f"  removed {p.name} (covered by {target.name})", flush=True)


def tasks(start, end, out_dir):
    """(dataset, request, target, needs download) for every file of the period."""
    this_month = (date.today().year, date.today().month)
    months = months_between(start, min(end, this_month))
    out = []
    for year, ms in year_chunks(months).items():
        for name in AGERA5_VARIABLES:
            target = out_dir / "agera5" / f"{name}_{year}_{ms[0]:02d}-{ms[-1]:02d}.zip"
            out.append((AGERA5, agera5_request(name, year, ms), target,
                        not agera5_complete(target, year, ms[-1])))
    years = sorted({y for y, _ in months})
    month_numbers = sorted({m for _, m in months})
    for name in ERA5_LAND_VARIABLES:
        target = out_dir / ERA5_LAND_DIR / f"era5land_monthly_{name}.nc"
        out.append((ERA5_LAND, era5land_request(name, years, month_numbers), target, True))
    return out


class NoDataYet(Exception):
    """The CDS has no data yet for any day of the request (current month)."""


def retrieve(dataset, request, target):
    """One CDS request; written to a .part file first, then renamed."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    try:
        cdsapi.Client(quiet=True, progress=False).retrieve(dataset, request, str(part))
    except Exception as e:
        text = str(e)
        if "is available yet" in text or "NoDataError" in text:
            lines = [s.strip() for s in text.splitlines() if s.strip()]
            raise NoDataYet(next((s for s in lines if "latest date" in s), lines[0])) from None
        raise
    os.replace(part, target)
    return target


# %% (In Jupyter debug, don't run this cell)
def main(argv=None):
    parser = argparse.ArgumentParser(description="Download AgERA5 and ERA5-Land for the Netherlands.")
    parser.add_argument("--start", default=FIRST_MONTH, help="first month, YYYY-MM (default 1979-01)")
    parser.add_argument("--end", default=None, help="last month, YYYY-MM (default: this month)")
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help=f"output folder (default {DEFAULT_DIR})")
    parser.add_argument("--workers", type=int, default=WORKERS, help="parallel requests")
    args = parser.parse_args(argv)

    start = parse_month(args.start)
    end = parse_month(args.end) if args.end else (date.today().year, date.today().month)
    todo = [t for t in tasks(start, end, Path(args.dir)) if t[3]]
    print(f"{len(todo)} files to download into {args.dir} ({args.workers} at a time)", flush=True)

    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(retrieve, d, r, t): t for d, r, t, _ in todo}
        for i, job in enumerate(as_completed(jobs), 1):
            target = jobs[job]
            try:
                job.result()
                print(f"[{i}/{len(todo)}] {target.name}", flush=True)
                if target.suffix == ".zip":
                    remove_covered(target)
            except NoDataYet as e:
                print(f"[{i}/{len(todo)}] no data yet for {target.name}: {e}", flush=True)
            except Exception as e:  # keep going; report at the end
                failed.append(target.name)
                print(f"[{i}/{len(todo)}] FAILED {target.name}: {e}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} downloads failed (run again to retry): {failed}")


# %%
if __name__ == "__main__":
    main()
