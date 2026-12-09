#############################################################################
######  Climate sources: AgERA5 v2.0 (daily) and ERA5-Land (monthly)   ######
######  variables, column definitions and readers                      ######
#############################################################################
#
# Inputs are downloaded with download_climate.py into data/environment/climate/
# (gitignored). The variable dictionaries below are used both to request the
# data (download_climate.py) and to read it. Column definitions and units:
# zenodo/README.md; methods and NA rules: README.md, "Climate table".
#

import re
import zipfile

import netCDF4
import numpy as np
import pandas as pd

from common.paths import AGERA5_SUBDIR, CLIMATE_DIR, agera5_zips, era5_land_file

# ---- AgERA5 -----------------------------------------------------------------
# name: (CDS variable, CDS statistic or None, unit in the files, to output unit)
AGERA5_VARIABLES = {
    "tas": ("2m_temperature", "24_hour_mean", "K", lambda v: v - 273.15),
    "tasmax": ("2m_temperature", "24_hour_maximum", "K", lambda v: v - 273.15),
    "tasmin": ("2m_temperature", "24_hour_minimum", "K", lambda v: v - 273.15),
    "pr": ("precipitation_flux", None, "mm d-1", lambda v: v),
    "pet": ("reference_evapotranspiration", None, "mm d-1", lambda v: v),
    "rsds": ("solar_radiation_flux", None, "J m-2 d-1", lambda v: v / 1e6),  # → MJ m-2 d-1
    "vap": ("vapour_pressure", "24_hour_mean", "hPa", lambda v: v / 10),  # → kPa
    "clt": ("cloud_cover", "24_hour_mean", "(0-1)", lambda v: v * 100),  # fraction → %
    "wind": ("10m_wind_speed", "24_hour_mean", "m s-1", lambda v: v),
}
AGERA5_TIME_ORIGIN = pd.Timestamp("1900-01-01")
AGERA5_TIME_UNITS = re.compile(r"days since 1900-01-01( 00:00:00)?")  # both spellings occur
AGERA5_FILE_DATE = re.compile(r"_AgERA5_(\d{8})_")  # date in the name of each daily NetCDF

# ---- ERA5-Land --------------------------------------------------------------
# name: (CDS variable, CDS product type, unit in the file, name in the table,
#        to output unit, day of the month of the time stamps).
# The by-hour-of-day strd is stamped 00:00 on day 2, when day 1's accumulation ends.
ERA5_LAND_VARIABLES = {
    "sp": ("surface_pressure", "monthly_averaged_reanalysis",
           "Pa", "ps", lambda v: v / 1000, 1),  # → kPa
    "strd": ("surface_thermal_radiation_downwards", "monthly_averaged_reanalysis_by_hour_of_day",
             "J m**-2", "rlds", lambda v: v / 1e6, 2),  # mean daily accumulation → MJ m-2 d-1
}
ERA5_LAND_FINAL = "0001"  # expver of final data; 0005 = preliminary

# ---- columns of the climate table ----------------------------------------------
# column: (variable, monthly aggregation). AgERA5 variables are daily; ps and
# rlds are ERA5-Land monthly means (of daily values), so "sum" = mean × n_days.
MONTHLY = {
    "temp_mean_c": ("tas", "mean"),
    "temp_max_mean_c": ("tasmax", "mean"),
    "temp_min_mean_c": ("tasmin", "mean"),
    "precip_sum_mm": ("pr", "sum"),
    "rel_humidity_mean_pct": ("hurs", "mean"),
    "vpd_mean_kpa": ("vpd", "mean"),
    "cloud_cover_mean_pct": ("clt", "mean"),
    "solar_radiation_sum_mj_m2": ("rsds", "sum"),
    "longwave_radiation_sum_mj_m2": ("rlds", "sum"),
    "wind_speed_mean_m_s": ("wind", "mean"),
    "pet_sum_mm": ("pet", "sum"),
    "cmi_sum_mm": ("cmi", "sum"),
    "surface_pressure_mean_kpa": ("ps", "mean"),
}
ROUND_DIGITS = 2
TABLE_COLUMNS = ["plot_id", "year", "month", "n_days", "complete_month", *MONTHLY]


# ---- reading AgERA5 -----------------------------------------------------------
def agera5_member_date(member):
    """'YYYYMMDD' in the name of a daily AgERA5 NetCDF (…_AgERA5_20200701_…), or None."""
    match = AGERA5_FILE_DATE.search(member)
    return match.group(1) if match else None


def _agera5_member(z, member):
    """(date, lat, lon, values lat × lon, unit) of one daily NetCDF in a zip."""
    with netCDF4.Dataset("mem", memory=z.read(member)) as ds:
        ds.set_auto_mask(False)
        name = next(k for k in ds.variables if k not in ("crs", "time", "lat", "lon"))
        var = ds[name]
        values = var[0].astype(np.float32)
        values[values == var._FillValue] = np.nan
        day = AGERA5_TIME_ORIGIN + pd.Timedelta(days=float(ds["time"][0]))
        if not AGERA5_TIME_UNITS.fullmatch(ds["time"].units):
            raise SystemExit(f"{member}: unexpected time units {ds['time'].units!r}")
        return day, np.round(ds["lat"][:], 2), np.round(ds["lon"][:], 2), values, var.units


def read_agera5(name, climate_dir=CLIMATE_DIR):
    """
    Daily values of one AgERA5 variable (AGERA5_VARIABLES name) in the
    output unit: (days, values days × lat × lon, lat, lon). Fails if the grid
    or unit changes between files, or if days are missing or repeated.
    """
    zips = agera5_zips(climate_dir, name)
    if not zips:
        raise SystemExit(f"no AgERA5 files for {name} in {climate_dir}/{AGERA5_SUBDIR}")
    _, _, unit_in, convert = AGERA5_VARIABLES[name]
    days, layers, grid = [], [], None
    for p in zips:
        with zipfile.ZipFile(p) as z:
            for member in sorted(z.namelist()):
                day, lat, lon, values, unit = _agera5_member(z, member)
                if day.strftime("%Y%m%d") != agera5_member_date(member):
                    raise SystemExit(f"{p.name}/{member}: time does not match the file name")
                if unit != unit_in:
                    raise SystemExit(f"{name}: unit {unit!r}, expected {unit_in!r}")
                if grid is None:
                    grid = (lat, lon)
                elif not (np.array_equal(lat, grid[0]) and np.array_equal(lon, grid[1])):
                    raise SystemExit(f"{p.name}/{member}: other grid than the other files")
                days.append(day)
                layers.append(values)
    days = pd.DatetimeIndex(days)
    order = np.argsort(days.values, kind="stable")
    days, values = days[order], np.stack(layers)[order]
    expected = pd.date_range(days[0], days[-1], freq="D")
    if not days.equals(expected):
        missing = expected.difference(days)
        repeated = days[days.duplicated()]
        raise SystemExit(f"{name}: {len(missing)} days missing, {len(repeated)} repeated "
                         f"between {days[0]:%Y-%m-%d} and {days[-1]:%Y-%m-%d}")
    return days, convert(values.astype(np.float64)), grid[0], grid[1]


# ---- reading ERA5-Land --------------------------------------------------------
def _era5land_file(climate_dir, k):
    """
    One ERA5-Land file: (months as periods, values in output units:
    months × lat × lon, lat, lon). Fails on an unexpected unit or time, or if
    months are missing or repeated.
    """
    _, _, unit, _, convert, day = ERA5_LAND_VARIABLES[k]
    path = era5_land_file(climate_dir, k)
    if not path.exists():
        raise SystemExit(f"no ERA5-Land file {path}; run download_climate.py")
    with netCDF4.Dataset(path) as ds:
        ds.set_auto_mask(True)
        if ds["valid_time"].units != "seconds since 1970-01-01":
            raise SystemExit(f"{path.name}: unexpected time units {ds['valid_time'].units!r}")
        time = pd.DatetimeIndex(pd.to_datetime(ds["valid_time"][:].data, unit="s"))
        if ds[k].units != unit:
            raise SystemExit(f"{path.name}: {k} unit {ds[k].units!r}, expected {unit!r}")
        values = convert(ds[k][:].astype(np.float64).filled(np.nan))
        expver = np.asarray(ds["expver"][:], dtype=str) if "expver" in ds.variables else None
        lat, lon = np.round(ds["latitude"][:].data, 2), np.round(ds["longitude"][:].data, 2)
    if not ((time.day == day) & (time == time.normalize())).all():
        raise SystemExit(f"{path.name}: times are not 00:00 on day {day} of the month")
    order = np.argsort(time.values, kind="stable")
    periods = time[order].to_period("M")
    if not periods.equals(pd.period_range(periods[0], periods[-1], freq="M")):
        raise SystemExit(f"{path.name}: months missing or repeated")
    if expver is not None and (expver != ERA5_LAND_FINAL).any():
        prelim = periods[expver[order] != ERA5_LAND_FINAL]
        print(f"  {k}: preliminary months (expver ≠ {ERA5_LAND_FINAL}): {prelim[0]} .. {prelim[-1]}")
    return periods, values[order], lat, lon


def read_era5land(climate_dir=CLIMATE_DIR):
    """
    ERA5-Land monthly means in output units: (months, {"ps": kPa, "rlds":
    MJ m-2 d-1}: months × lat × lon, lat, lon), months as year * 100 + month,
    for the months that every variable has.
    """
    files = {ERA5_LAND_VARIABLES[k][3]: _era5land_file(climate_dir, k) for k in ERA5_LAND_VARIABLES}
    _, _, lat, lon = next(iter(files.values()))
    if not all(np.array_equal(la, lat) and np.array_equal(lo, lon) for _, _, la, lo in files.values()):
        raise SystemExit("ERA5-Land files are on different grids")
    first = max(p[0] for p, *_ in files.values())
    last = min(p[-1] for p, *_ in files.values())
    if first > last:
        raise SystemExit("ERA5-Land files have no month in common")
    common = pd.period_range(first, last, freq="M")
    for name, (p, *_) in files.items():
        if len(p) != len(common):
            print(f"  {name}: months outside {first} .. {last} left out ({p[0]} .. {p[-1]} in the file)")
    values = {name: v[p.get_indexer(common)] for name, (p, v, _, _) in files.items()}
    months = (common.year * 100 + common.month).to_numpy()
    return months, values, lat, lon
