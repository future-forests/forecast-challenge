#############################################################################
######  Climate table methods: plot → climate cell, derived variables  ######
######  (FAO-56), monthly aggregation, table assembly                  ######
#############################################################################
#
# Plot locations come from plot_locations.load_plot_locations, which reduces
# each plot to the centre of its INSPIRE 1 km cell; the exact plot centre is
# never used here. No coordinate column is written.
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

import numpy as np
import pandas as pd

from climate.sources import (
    AGERA5_VARIABLES,
    MONTHLY,
    ROUND_DIGITS,
    TABLE_COLUMNS,
    read_agera5,
    read_era5land,
)
from common.coordinate_systems import PLOT_CRS, WGS84, transformer
from nbi.inventory import plot_id_sort_key
from common.paths import CLIMATE_DIR

KM_PER_DEGREE = 111.2
HALF_CELL_DEG = 0.05


# ---- plots → cells ------------------------------------------------------------
def plot_lat_lon(locations):
    """WGS84 lat, lon of the plots' INSPIRE 1 km cell centres (RD New x, y)."""
    lon, lat = transformer(PLOT_CRS, WGS84).transform(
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
    for name in AGERA5_VARIABLES:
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
    plots = sorted(plot_cell.index, key=plot_id_sort_key)
    cell = plot_cell.loc[plots].to_numpy()
    n_m = len(months)
    out = pd.DataFrame({"plot_id": np.repeat(plots, n_m)})
    for c in ("year", "month", "n_days", "complete_month"):
        out[c] = np.tile(months[c].to_numpy(), len(plots))
    for col, v in values.items():
        out[col] = np.round(v[:, cell].T.reshape(-1), ROUND_DIGITS)
    return out[TABLE_COLUMNS]
