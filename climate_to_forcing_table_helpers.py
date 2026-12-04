#############################################################################
######  Helper functions: daily AgERA5 v2.0 and monthly ERA5-Land       ######
######  → monthly climate forcings, one row per plot × year × month     ######
#############################################################################
#
# Inputs are downloaded with download_climate.py into data/environment/climate/
# (gitignored). Plot locations come from
# environment_to_forcing_table_helpers.load_plot_locations, which reduces each
# plot to the centre of its INSPIRE 1 km cell; the exact plot centre is never
# used here. No coordinate column is written.
#
# Grid: AgERA5 and ERA5-Land share one grid of 0.1° cells. Each plot (i.e. the
# centre of its 1 km cell) takes the nearest AgERA5 cell with data on every
# day (its own cell, or a neighbouring land cell for plots on the coast).
# Each cell takes the ERA5-Land point at the same place, or the nearest
# ERA5-Land point with data (coast, islands).
# Plots in the same cell have identical values.
#
# Days and months: AgERA5 days are local-time days, as AgERA5 defines them;
# its variables are aggregated from the days of each month. ERA5-Land comes as
# monthly means (UTC): surface pressure is the monthly mean; downward longwave
# radiation is the monthly mean of the daily 00 → 24 UTC accumulation, times
# n_days for the monthly total. The table holds the months that have both
# AgERA5 days and an ERA5-Land monthly mean.
#

import calendar
import re
import zipfile
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
from pyproj import Transformer

from environment_to_forcing_table_helpers import PLOT_CRS, WGS84

# ---- paths ------------------------------------------------------------------
CLIMATE_DIR = Path("data/environment/climate")  # download_climate.py --dir

# ---- AgERA5 -----------------------------------------------------------------
# name (download_climate.AGERA5_VARIABLES): (unit in the files, to output unit)
AGERA5_UNITS = {
    "tas": ("K", lambda v: v - 273.15),
    "tasmax": ("K", lambda v: v - 273.15),
    "tasmin": ("K", lambda v: v - 273.15),
    "pr": ("mm d-1", lambda v: v),
    "pet": ("mm d-1", lambda v: v),
    "rsds": ("J m-2 d-1", lambda v: v / 1e6),  # → MJ m-2 d-1
    "vap": ("hPa", lambda v: v / 10),  # → kPa
    "clt": ("(0-1)", lambda v: v * 100),  # fraction → %
    "wind": ("m s-1", lambda v: v),
}
AGERA5_TIME_ORIGIN = pd.Timestamp("1900-01-01")
AGERA5_TIME_UNITS = re.compile(r"days since 1900-01-01( 00:00:00)?")  # both spellings occur
AGERA5_FILE_DATE = re.compile(r"_AgERA5_(\d{8})_")

# ---- ERA5-Land --------------------------------------------------------------
ERA5_LAND_DIR = "era5_land_monthly"  # download_climate.ERA5_LAND_DIR
# file variable (download_climate.ERA5_LAND_VARIABLES): (unit in the file, name
# in the table, to output unit, day of the month of the time stamps). The
# by-hour-of-day strd is stamped 00:00 on day 2, when day 1's accumulation ends.
ERA5_LAND_UNITS = {
    "sp": ("Pa", "ps", lambda v: v / 1000, 1),  # → kPa
    "strd": ("J m**-2", "rlds", lambda v: v / 1e6, 2),  # mean daily accumulation → MJ m-2 d-1
}
ERA5_LAND_FINAL = "0001"  # expver of final data; 0005 = preliminary

KM_PER_DEGREE = 111.2
HALF_CELL_DEG = 0.05

# ---- monthly table ------------------------------------------------------------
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
    Daily values of one AgERA5 variable (download_climate.py name) in the
    output unit: (days, values days × lat × lon, lat, lon). Fails if the grid
    or unit changes between files, or if days are missing or repeated.
    """
    zips = sorted(Path(climate_dir, "agera5").glob(f"{name}_*.zip"))
    if not zips:
        raise SystemExit(f"no AgERA5 files for {name} in {climate_dir}/agera5")
    unit_in, convert = AGERA5_UNITS[name]
    days, layers, grid = [], [], None
    for p in zips:
        with zipfile.ZipFile(p) as z:
            for member in sorted(z.namelist()):
                day, lat, lon, values, unit = _agera5_member(z, member)
                if day.strftime("%Y%m%d") != AGERA5_FILE_DATE.search(member).group(1):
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
    unit, _, convert, day = ERA5_LAND_UNITS[k]
    path = Path(climate_dir, ERA5_LAND_DIR, f"era5land_monthly_{k}.nc")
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
    files = {ERA5_LAND_UNITS[k][1]: _era5land_file(climate_dir, k) for k in ERA5_LAND_UNITS}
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


# ---- plots → cells ------------------------------------------------------------
def plot_lat_lon(locations):
    """WGS84 lat, lon of the plots' INSPIRE 1 km cell centres (RD New x, y)."""
    lon, lat = Transformer.from_crs(PLOT_CRS, WGS84, always_xy=True).transform(
        locations["x"].to_numpy(float), locations["y"].to_numpy(float))
    return np.asarray(lat), np.asarray(lon)


def nearest_valid_cell(plat, plon, lat, lon, valid):
    """
    Flat index (lat × lon) of the nearest cell centre with valid data for each
    point, and the distance to it in km. Ties (common between grid points:
    e.g. the points north and south of a sea cell) go to the southern, then
    the western candidate.
    """
    glat, glon = np.meshgrid(lat, lon, indexing="ij")
    cand = np.flatnonzero(valid.ravel())
    cand = cand[np.lexsort((glon.ravel()[cand], glat.ravel()[cand]))]  # south → north, west → east
    dy = (plat[:, None] - glat.ravel()[cand][None, :]) * KM_PER_DEGREE
    dx = ((plon[:, None] - glon.ravel()[cand][None, :]) * KM_PER_DEGREE
          * np.cos(np.radians(plat[:, None])))
    dist = np.hypot(dx, dy)
    j = np.argmin(np.round(dist, 3), axis=1)  # 1 m: equal distances are ties
    return cand[j], dist[np.arange(len(plat)), j]


# ---- daily values per cell ----------------------------------------------------
def es_kpa(t_c):
    """Saturation vapour pressure (kPa) at t_c °C (FAO-56 eq. 11)."""
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))


def build_daily_cells(locations, climate_dir=CLIMATE_DIR):
    """
    Daily AgERA5 and monthly ERA5-Land climate of the cells that hold the located plots.

    Returns (days, daily, land, plot_cell):
      days       DatetimeIndex, the AgERA5 days
      daily      {variable: days × cells}, AgERA5 and derived, output units (see MONTHLY)
      land       {"months": year * 100 + month, "ps", "rlds": months × cells}, ERA5-Land
                 monthly means of the months with AgERA5 days
      plot_cell  Series plot_id → cell number (0..n_cells-1), located plots only
    """
    located = locations[locations["x"].notna()]
    plat, plon = plot_lat_lon(located)

    print("AgERA5 v2.0")
    raw, a_days, lat, lon = {}, None, None, None
    for name in AGERA5_UNITS:
        d, v, la, lo = read_agera5(name, climate_dir)
        if a_days is None:
            a_days, lat, lon = d, la, lo
        elif not (d.equals(a_days) and np.array_equal(la, lat) and np.array_equal(lo, lon)):
            raise SystemExit(f"{name}: other days or grid than tas")
        raw[name] = v
        print(f"  {name}: {d[0]:%Y-%m-%d} .. {d[-1]:%Y-%m-%d}")
    valid = np.all([np.isfinite(v).all(axis=0) for v in raw.values()], axis=0)

    pick, dist = nearest_valid_cell(plat, plon, lat, lon, valid)
    iy, ix = np.unravel_index(pick, valid.shape)
    moved = (np.abs(plat - lat[iy]) > HALF_CELL_DEG + 1e-9) | (np.abs(plon - lon[ix]) > HALF_CELL_DEG + 1e-9)
    cells = sorted(set(zip(iy.tolist(), ix.tolist())))
    cell_no = {c: k for k, c in enumerate(cells)}
    plot_cell = pd.Series([cell_no[c] for c in zip(iy.tolist(), ix.tolist())],
                          index=located.index, name="cell")
    print(f"  {len(located)} plots in {len(cells)} cells; max distance to the cell centre "
          f"{dist.max():.1f} km; {int(moved.sum())} coastal plots use a neighbouring land cell")
    cy, cx = np.array([c[0] for c in cells]), np.array([c[1] for c in cells])
    daily = {k: v[:, cy, cx] for k, v in raw.items()}
    del raw

    es = (es_kpa(daily["tasmax"]) + es_kpa(daily["tasmin"])) / 2  # FAO-56 eq. 12
    ea = daily["vap"]
    daily["hurs"] = np.minimum(ea / es, 1) * 100
    daily["vpd"] = np.maximum(es - ea, 0)
    daily["cmi"] = daily["pr"] - daily["pet"]

    print("ERA5-Land monthly means")
    months, land, elat, elon = read_era5land(climate_dir)
    keep = np.isin(months, np.unique(a_days.year * 100 + a_days.month))
    if not keep.any():
        raise SystemExit("ERA5-Land: no month in common with AgERA5")
    months, land = months[keep], {k: v[keep] for k, v in land.items()}
    # Sea points are NaN in every month.
    land_valid = np.all([np.isfinite(v).all(axis=0) for v in land.values()], axis=0)
    epick, edist = nearest_valid_cell(lat[cy], lon[cx], elat, elon, land_valid)
    ey, ex = np.unravel_index(epick, land_valid.shape)
    n_moved = int((edist > 1e-3).sum())
    n_plots_moved = int(np.isin(plot_cell.to_numpy(), np.flatnonzero(edist > 1e-3)).sum())
    print(f"  {months[0] // 100}-{months[0] % 100:02d} .. {months[-1] // 100}-{months[-1] % 100:02d}; "
          f"{n_moved} of {len(cells)} cells ({n_plots_moved} plots) use the nearest ERA5-Land "
          f"point with data, max {edist.max():.0f} km away")
    land = {"months": months, **{k: v[:, ey, ex] for k, v in land.items()}}
    return a_days, daily, land, plot_cell


# ---- monthly table ------------------------------------------------------------
def monthly_cells(days, daily, land):
    """
    Monthly values per cell, for the months with AgERA5 days and an ERA5-Land
    monthly mean: (months DataFrame year, month, n_days; {column: months × cells}).
    """
    key = days.year * 100 + days.month
    codes, inverse = np.unique(key, return_inverse=True)
    counts = np.bincount(inverse)
    keep = np.isin(codes, land["months"])
    if not (np.diff(np.flatnonzero(keep)) == 1).all():
        raise SystemExit("ERA5-Land: months missing inside the AgERA5 period")
    left_out = codes[~keep]
    if len(left_out):
        print("Months without an ERA5-Land monthly mean (left out): "
              + ", ".join(f"{c // 100}-{c % 100:02d}" for c in left_out))
    li = pd.Index(land["months"]).get_indexer(codes[keep])
    out = {}
    for col, (var, how) in MONTHLY.items():
        if var in land:  # monthly mean of daily values
            v = land[var][li]
            out[col] = v * counts[keep][:, None] if how == "sum" else v
        else:
            v = daily[var]
            s = np.zeros((len(codes), v.shape[1]))
            np.add.at(s, inverse, v)
            out[col] = (s / counts[:, None] if how == "mean" else s)[keep]
    kept = codes[keep]
    months = pd.DataFrame({"year": kept // 100, "month": kept % 100, "n_days": counts[keep]})
    return months, out


def build_climate_table(days, daily, land, plot_cell):
    """One row per located plot × year × month; plot_id sorted numerically."""
    months, values = monthly_cells(days, daily, land)
    in_month = [calendar.monthrange(y, m)[1] for y, m in zip(months.year, months.month)]
    months["complete_month"] = months["n_days"].to_numpy() == np.array(in_month)
    plots = sorted(plot_cell.index, key=int)
    cell = plot_cell.loc[plots].to_numpy()
    n_m = len(months)
    out = pd.DataFrame({"plot_id": np.repeat(plots, n_m)})
    for c in ("year", "month", "n_days", "complete_month"):
        out[c] = np.tile(months[c].to_numpy(), len(plots))
    for col, v in values.items():
        out[col] = np.round(v[:, cell].T.reshape(-1), ROUND_DIGITS)
    return out[TABLE_COLUMNS]


# ---- checks -------------------------------------------------------------------
def check_climate_table(table, locations):
    """Coverage, completeness and range checks; prints a summary."""
    located = set(locations.index[locations["x"].notna()])
    assert set(table["plot_id"]) == located, "plots differ from the located forecast plots"
    n_months = table.groupby("plot_id").size()
    assert n_months.nunique() == 1, "every plot needs the same months"
    assert not table.duplicated(["plot_id", "year", "month"]).any(), "one row per plot × month"
    values = table[list(MONTHLY)]
    assert values.notna().all().all(), "missing climate values"
    ranges = {"temp_mean_c": (-30, 40), "temp_max_mean_c": (-30, 45), "temp_min_mean_c": (-40, 35),
              "precip_sum_mm": (0, 1000), "rel_humidity_mean_pct": (0, 100), "vpd_mean_kpa": (0, 5),
              "cloud_cover_mean_pct": (0, 100), "solar_radiation_sum_mj_m2": (0, 1000),
              "longwave_radiation_sum_mj_m2": (0, 1500), "wind_speed_mean_m_s": (0, 30),
              "pet_sum_mm": (0, 300), "surface_pressure_mean_kpa": (90, 106)}
    for col, (lo, hi) in ranges.items():
        n_bad = int(((table[col] < lo) | (table[col] > hi)).sum())
        if n_bad:
            raise ValueError(f"{col}: {n_bad} values outside [{lo}, {hi}]")
    order = ((table["temp_min_mean_c"] > table["temp_mean_c"])
             | (table["temp_mean_c"] > table["temp_max_mean_c"]))
    if order.any():
        raise ValueError(f"{int(order.sum())} months with mean temperature outside min..max")
    first = table.iloc[0]
    last = table.iloc[n_months.iloc[0] - 1]
    incomplete = table.loc[~table["complete_month"], ["year", "month", "n_days"]].drop_duplicates()
    print(f"{table['plot_id'].nunique()} plots × {n_months.iloc[0]} months "
          f"({first.year}-{first.month:02d} .. {last.year}-{last.month:02d}) = {len(table):,} rows")
    print("Incomplete months: " + (", ".join(f"{r.year}-{r.month:02d} ({r.n_days} days)"
                                             for r in incomplete.itertuples()) or "none"))
