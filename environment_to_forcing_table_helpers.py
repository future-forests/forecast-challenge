#############################################################################
######  Helper functions: terrain (ASTER GDEM v3) and soil (SoilGrids  ######
######  2.0) rasters → static environmental forcings, one row per plot ######
#############################################################################
#
# Inputs are downloaded with download_environment.py (see README, "Environmental forcing")
# into data/environment/ (gitignored). Only the conversion lives here.
#
# Plot locations are read from data/NBI7_coordinates.xlsx (RD New,
# EPSG:28992) and immediately reduced to the INSPIRE 1 km × 1 km grid cell
# (ETRS89-LAEA, EPSG:3035) that holds the plot. Every forcing is a mean over
# that cell; the exact plot centre is never used beyond the loader. The cell
# code is written, no coordinate column is.
#

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import CRS, Geod, Transformer

# ---- paths ------------------------------------------------------------------
DEFAULT_COORDINATES = "data/NBI7_coordinates.xlsx"  # sheet plotdata: plotnummer, x, y
DEFAULT_NBI7_PLOTS = "data/NBI7_plotmetingen.csv"  # plot_number_old (replacement link)
DEFAULT_FORECAST_TABLE = "output/nbi_forecast.csv"  # plot ids to cover
ENV_DIR = Path("data/environment")
ASTER_DIR = ENV_DIR / "aster_gdem_v3"  # ASTGTMV003_N52E005_dem.tif, ...
SOILGRIDS_DIR = ENV_DIR / "soilgrids"  # <prop>/<prop>_<depth>_mean.tif, wrb/

PLOT_CRS = "EPSG:28992"  # Amersfoort / RD New
WGS84 = "EPSG:4326"

# ---- INSPIRE 1 km grid ------------------------------------------------------
# Plots are aggregated to the INSPIRE-compliant 1 km × 1 km grid (Directive
# 2007/2/EC), as in EU-Forest (Mauri et al. 2017, doi:10.1038/sdata.2016.123).
# Cell codes follow the EEA reference grid: 1kmE<easting km>N<northing km> of
# the lower-left corner, e.g. 1kmE3960N3200.
INSPIRE_CRS = "EPSG:3035"  # ETRS89-LAEA
INSPIRE_CELL_M = 1000.0

# ---- terrain ----------------------------------------------------------------
# ASTER GDEM v3: 1 arc-second (~31 m N–S, ~19 m E–W at 52° N), EPSG:4326.
# Elevation (bilinear) and slope (Horn 1981, 3 × 3 finite differences on
# bilinear elevations TERRAIN_SPACING_M apart along true north and east) are
# computed at TERRAIN_SAMPLES × TERRAIN_SAMPLES points ~30 m apart covering
# the 1 km cell, then averaged. Aspect is not kept: the aspect of a 1 km cell
# in the Netherlands carries little information.
TERRAIN_SPACING_M = 30.0
TERRAIN_SAMPLES = 33  # 33 × 33 points, 1000 / 33 ≈ 30 m apart
TERRAIN_CHUNK_CELLS = 200  # cells per terrain batch (memory)
ASTER_NODATA = -9999  # ASTER void value; the GeoTIFFs carry no nodata tag

# ---- soil (SoilGrids 2.0, 250 m, mean prediction) ----------------------------
# Sampled (cell holding the point) at SOIL_SAMPLES × SOIL_SAMPLES points 50 m
# apart covering the 1 km cell, so each SoilGrids cell is weighted by its
# overlap with the 1 km cell. Properties: mean of the valid points. WRB: most
# frequent class (ties → lowest class number). No data (water, built-up)
# is skipped; NA when no point of the 1 km cell has data.
SOIL_SAMPLES = 20  # 20 × 20 points, 50 m apart
SOIL_DEPTHS = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm")
SOIL_STATISTIC = "mean"
# SoilGrids property → (output name, unit suffix, divisor to conventional units)
SOIL_PROPERTIES = {
    "clay": ("clay", "pct", 10.0),  # g/kg → %, fine earth fraction (< 2 mm)
    "silt": ("silt", "pct", 10.0),
    "sand": ("sand", "pct", 10.0),
    "phh2o": ("ph_h2o", None, 10.0),  # pH × 10 → pH (water)
}
WRB_RASTER = "wrb/MostProbable.tif"  # most probable WRB (2006) reference soil group
WRB_LEGEND = "wrb/MostProbable.rat.json"


def soil_column(prop, depth):
    """clay, 0-5cm → clay_0_5cm_pct; phh2o, 0-5cm → ph_h2o_0_5cm."""
    name, unit, _ = SOIL_PROPERTIES[prop]
    col = f"{name}_{depth.replace('-', '_')}"
    return f"{col}_{unit}" if unit else col


SOIL_COLUMNS = [soil_column(p, d) for p in SOIL_PROPERTIES for d in SOIL_DEPTHS]

# ---- rounding ----------------------------------------------------------------
# Soil keeps the SoilGrids precision (0.1 % texture, 0.1 pH unit).
ROUNDING = {"elevation_m": 0, "slope_deg": 1, **{c: 1 for c in SOIL_COLUMNS}}

TABLE_COLUMNS = ["plot_id", "location_plot_id", "inspire_1km_cell", "elevation_m",
                 "slope_deg", "soil_wrb_group", *SOIL_COLUMNS]


# ---- plots and locations ----------------------------------------------------
def load_plot_ids(path=DEFAULT_FORECAST_TABLE):
    """Plot ids of the forecast table (NBI6 ∪ NBI7), sorted numerically."""
    ids = pd.read_csv(path, usecols=["plot_id"], dtype={"plot_id": str})["plot_id"]
    return sorted(ids.unique(), key=int)


def load_plot_locations(plot_ids, coordinates_path=DEFAULT_COORDINATES,
                        nbi7_plots_path=DEFAULT_NBI7_PLOTS):
    """
    INSPIRE 1 km cell of each plot, indexed by plot_id.

    Coordinates exist for NBI7 plots only. An NBI6 plot id without NBI7
    coordinates takes those of its NBI7 replacement plot (id ≥ 91000 with
    plot_number_old = the NBI6 id), set up at the same location (NBI7 field
    instruction, WOt-technical report 151). location_plot_id is the plot
    whose location was used; NA when no location is known.

    The exact plot centre does not leave this function. Columns:
      location_plot_id   see above
      inspire_1km_cell   EEA cell code, e.g. 1kmE3960N3200
      cell_e, cell_n     lower-left corner of the cell, EPSG:3035 (m)
      x, y               centre of the cell, RD New (m), for the climate cells
    """
    xy = pd.read_excel(coordinates_path, sheet_name="plotdata",
                       usecols=["plotnummer", "x", "y"])
    xy["plotnummer"] = xy["plotnummer"].astype(str)
    xy = xy.set_index("plotnummer")[["x", "y"]]

    nbi7 = pd.read_csv(nbi7_plots_path, usecols=["plot_number", "plot_number_old"],
                       dtype=str).dropna()
    nbi7["plot_number_old"] = nbi7["plot_number_old"].astype(float).astype(int).astype(str)
    replaced_by = nbi7.groupby("plot_number_old")["plot_number"].agg(list)
    if (replaced_by.str.len() > 1).any():
        warnings.warn("Some old plot ids have several replacement plots; "
                      "the lowest replacement id is used.")
    replaced_by = replaced_by.map(lambda ids: min(ids, key=int))

    loc = pd.DataFrame(index=pd.Index(plot_ids, name="plot_id"))
    source = [p if p in xy.index else replaced_by.get(p) for p in loc.index]
    loc["location_plot_id"] = pd.array(
        [s if s in xy.index else pd.NA for s in source], dtype="string")
    has = loc["location_plot_id"].notna().to_numpy()
    loc["x"], loc["y"] = np.nan, np.nan
    src_ids = loc.loc[has, "location_plot_id"].to_numpy()
    loc.loc[has, "x"] = xy.loc[src_ids, "x"].to_numpy()
    loc.loc[has, "y"] = xy.loc[src_ids, "y"].to_numpy()
    n_repl = int((has & (loc["location_plot_id"] != loc.index).fillna(False)).sum())
    print(f"Locations: {int(has.sum())} of {len(loc)} plots "
          f"({n_repl} via replacement plot), {int((~has).sum())} without location")

    # Snap to the INSPIRE 1 km cell; the exact centre is dropped here.
    e, n = _transformer(PLOT_CRS, INSPIRE_CRS).transform(
        loc["x"].to_numpy(float), loc["y"].to_numpy(float))
    loc["cell_e"] = np.floor(np.asarray(e) / INSPIRE_CELL_M) * INSPIRE_CELL_M
    loc["cell_n"] = np.floor(np.asarray(n) / INSPIRE_CELL_M) * INSPIRE_CELL_M
    loc["inspire_1km_cell"] = pd.array(
        [inspire_cell_code(ce, cn) if np.isfinite(ce) else pd.NA
         for ce, cn in zip(loc["cell_e"], loc["cell_n"])], dtype="string")
    half = INSPIRE_CELL_M / 2
    cx, cy = _transformer(INSPIRE_CRS, PLOT_CRS).transform(
        loc["cell_e"].to_numpy() + half, loc["cell_n"].to_numpy() + half)
    loc["x"] = np.where(has, np.asarray(cx), np.nan)
    loc["y"] = np.where(has, np.asarray(cy), np.nan)
    loc.loc[~has, ["cell_e", "cell_n"]] = np.nan
    loc.loc[~has, "inspire_1km_cell"] = pd.NA
    print(f"INSPIRE 1 km cells: {loc['inspire_1km_cell'].nunique()} "
          f"for {int(has.sum())} located plots")
    return loc[["location_plot_id", "inspire_1km_cell", "cell_e", "cell_n", "x", "y"]]


def inspire_cell_code(cell_e, cell_n):
    """EEA reference grid code of the 1 km cell with lower-left corner (m)."""
    return f"1kmE{int(cell_e // 1000)}N{int(cell_n // 1000)}"


def cell_sample_points(cell_e, cell_n, k):
    """
    k × k points at the centres of a regular k × k split of each 1 km cell
    (EPSG:3035). Returns e, n of shape (n_cells, k * k).
    """
    off = (np.arange(k) + 0.5) * INSPIRE_CELL_M / k
    oe, on = np.meshgrid(off, off)
    e = np.asarray(cell_e, float)[:, None] + oe.ravel()[None, :]
    n = np.asarray(cell_n, float)[:, None] + on.ravel()[None, :]
    return e, n


# ---- raster sampling --------------------------------------------------------
def _transformer(src_crs, dst_crs):
    return Transformer.from_crs(CRS.from_user_input(src_crs),
                                CRS.from_user_input(dst_crs), always_xy=True)


def sample_points(path, x, y, src_crs=INSPIRE_CRS):
    """
    Raster value of the cell holding each point (x, y in src_crs, metres);
    NaN on no data or outside the raster.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    values = np.full(x.shape, np.nan)
    with rasterio.open(path) as src:
        px, py = _transformer(src_crs, src.crs).transform(x, y)
        data = src.read(1, masked=True)
        col_f, row_f = ~src.transform * (np.asarray(px), np.asarray(py))
    valid = ~np.ma.getmaskarray(data)
    data = data.filled(0).astype(float)
    r = np.floor(np.asarray(row_f)).astype(int)
    c = np.floor(np.asarray(col_f)).astype(int)
    inside = (r >= 0) & (r < data.shape[0]) & (c >= 0) & (c < data.shape[1])
    ok = inside.copy()
    ok[inside] = valid[r[inside], c[inside]]
    values[ok] = data[r[ok], c[ok]]
    return values


def _row_mode(values):
    """Most frequent finite value per row (ties → lowest); NaN if none."""
    out = np.full(values.shape[0], np.nan)
    for i, row in enumerate(values):
        row = row[np.isfinite(row)]
        if len(row):
            u, cnt = np.unique(row, return_counts=True)
            out[i] = u[np.argmax(cnt)]
    return out


# ---- terrain ----------------------------------------------------------------
def aster_tile_name(lat, lon):
    """ASTER GDEM v3 tile holding (lat, lon), e.g. N52E005."""
    la, lo = int(np.floor(lat)), int(np.floor(lon))
    return f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def _aster_tile_paths(aster_dir):
    paths = {}
    for p in Path(aster_dir).glob("*"):
        name = p.name.upper()
        if name.startswith("ASTGTMV003_") and name.endswith("_DEM.TIF"):
            paths[name.split("_")[1]] = p
    return paths


def sample_dem_bilinear(lat, lon, aster_dir=ASTER_DIR):
    """Bilinear ASTER elevation (m) at WGS84 points; NaN on voids or no tile."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    z = np.full(lat.shape, np.nan)
    tiles = _aster_tile_paths(aster_dir)
    ok = np.isfinite(lat) & np.isfinite(lon)
    keys = np.array([aster_tile_name(a, o) if g else ""
                     for a, o, g in zip(lat, lon, ok)])
    missing = sorted(set(keys[ok]) - set(tiles))
    if missing:
        warnings.warn(f"Missing ASTER tiles (elevation NA there): {missing}")
    for key in sorted(set(keys[ok]) & set(tiles)):
        idx = np.flatnonzero(keys == key)
        with rasterio.open(tiles[key]) as src:
            dem = src.read(1).astype(float)
            nodata = src.nodata if src.nodata is not None else ASTER_NODATA
            inv = ~src.transform
        dem[dem == nodata] = np.nan
        col_f, row_f = inv * (lon[idx], lat[idx])
        col_f = np.asarray(col_f) - 0.5  # pixel-centre convention
        row_f = np.asarray(row_f) - 0.5
        c0 = np.clip(np.floor(col_f).astype(int), 0, dem.shape[1] - 2)
        r0 = np.clip(np.floor(row_f).astype(int), 0, dem.shape[0] - 2)
        fc, fr = col_f - c0, row_f - r0
        z[idx] = ((1 - fr) * ((1 - fc) * dem[r0, c0] + fc * dem[r0, c0 + 1])
                  + fr * ((1 - fc) * dem[r0 + 1, c0] + fc * dem[r0 + 1, c0 + 1]))
    return z


def horn_slope(z, spacing_m):
    """
    Horn (1981) slope (°) from 3 × 3 elevations z[..., row, col] with rows
    north → south and columns west → east.
    """
    a, b, c = z[..., 0, 0], z[..., 0, 1], z[..., 0, 2]
    d, f = z[..., 1, 0], z[..., 1, 2]
    g, h, i = z[..., 2, 0], z[..., 2, 1], z[..., 2, 2]
    dz_dx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * spacing_m)  # towards east
    dz_dy = ((a + 2 * b + c) - (g + 2 * h + i)) / (8 * spacing_m)  # towards north
    return np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))


def terrain_at_points(lat, lon, aster_dir=ASTER_DIR, spacing_m=TERRAIN_SPACING_M):
    """Elevation (m) and slope (°) at WGS84 points."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    geod = Geod(ellps="WGS84")
    north = np.array([[1, 1, 1], [0, 0, 0], [-1, -1, -1]]) * spacing_m
    east = np.array([[-1, 0, 1], [-1, 0, 1], [-1, 0, 1]]) * spacing_m
    z = np.full(lat.shape + (3, 3), np.nan)
    ok = np.isfinite(lat) & np.isfinite(lon)
    for r in range(3):
        for c in range(3):
            dn, de = north[r, c], east[r, c]
            la, lo = lat.copy(), lon.copy()
            if dn or de:
                n = int(ok.sum())
                lo[ok], la[ok], _ = geod.fwd(
                    lon[ok], lat[ok], np.full(n, np.degrees(np.arctan2(de, dn))),
                    np.full(n, np.hypot(dn, de)))
            z[:, r, c] = sample_dem_bilinear(la, lo, aster_dir)
    return z[:, 1, 1], horn_slope(z, spacing_m)


# ---- build table ------------------------------------------------------------
def terrain_cell_means(cell_e, cell_n, aster_dir=ASTER_DIR, k=TERRAIN_SAMPLES):
    """Mean elevation (m) and mean slope (°) over each 1 km cell."""
    cell_e, cell_n = np.asarray(cell_e, float), np.asarray(cell_n, float)
    elev = np.full(len(cell_e), np.nan)
    slope = np.full(len(cell_e), np.nan)
    to_wgs = _transformer(INSPIRE_CRS, WGS84)
    order = np.lexsort((cell_n, cell_e))  # west → east: few ASTER tiles per batch
    n_partial = 0
    for start in range(0, len(order), TERRAIN_CHUNK_CELLS):
        idx = order[start:start + TERRAIN_CHUNK_CELLS]
        e, n = cell_sample_points(cell_e[idx], cell_n[idx], k)
        lon, lat = to_wgs.transform(e.ravel(), n.ravel())
        z, s = terrain_at_points(np.asarray(lat), np.asarray(lon), aster_dir)
        z, s = z.reshape(e.shape), s.reshape(e.shape)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN cells
            elev[idx] = np.nanmean(z, axis=1)
            slope[idx] = np.nanmean(s, axis=1)
        n_partial += int((np.isnan(z).any(axis=1) & np.isfinite(z).any(axis=1)).sum())
    if n_partial:
        print(f"  {n_partial} cells partly without ASTER data (mean of the valid points)")
    return elev, slope


def build_environment_table(locations, aster_dir=ASTER_DIR,
                            soilgrids_dir=SOILGRIDS_DIR):
    """One row per plot: terrain and soil means over its INSPIRE 1 km cell."""
    soilgrids_dir = Path(soilgrids_dir)
    out = pd.DataFrame({"plot_id": locations.index.to_numpy(),
                        "location_plot_id": locations["location_plot_id"].to_numpy(),
                        "inspire_1km_cell": locations["inspire_1km_cell"].to_numpy()})

    # One row per cell: plots in the same cell get identical values.
    cells = (locations.dropna(subset=["inspire_1km_cell"])
             .drop_duplicates("inspire_1km_cell")
             .set_index("inspire_1km_cell")[["cell_e", "cell_n"]])
    ce, cn = cells["cell_e"].to_numpy(), cells["cell_n"].to_numpy()
    per_cell = pd.DataFrame(index=cells.index)
    print(f"{len(cells)} INSPIRE 1 km cells")

    print("Terrain: ASTER GDEM v3")
    per_cell["elevation_m"], per_cell["slope_deg"] = terrain_cell_means(ce, cn, aster_dir)

    print("Soil: SoilGrids 2.0")
    e, n = cell_sample_points(ce, cn, SOIL_SAMPLES)
    legend = json.loads((soilgrids_dir / WRB_LEGEND).read_text())
    wrb = _row_mode(sample_points(soilgrids_dir / WRB_RASTER, e, n))
    per_cell["soil_wrb_group"] = pd.array(
        [legend.get(str(int(v))) if np.isfinite(v) else pd.NA for v in wrb],
        dtype="string")
    for prop, (_, _, divisor) in SOIL_PROPERTIES.items():
        for depth in SOIL_DEPTHS:
            col = soil_column(prop, depth)
            path = soilgrids_dir / prop / f"{prop}_{depth}_{SOIL_STATISTIC}.tif"
            vals = sample_points(path, e, n)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN cells
                per_cell[col] = np.nanmean(vals, axis=1) / divisor
    n_wrb = int(per_cell["soil_wrb_group"].isna().sum())
    n_prop = int(per_cell[SOIL_COLUMNS].isna().any(axis=1).sum())
    if n_wrb or n_prop:
        print(f"  cells without SoilGrids data (NA): {n_wrb} WRB group, "
              f"{n_prop} texture / pH")

    out = out.join(per_cell, on="inspire_1km_cell")
    for col, digits in ROUNDING.items():
        out[col] = out[col].round(digits)
    return out[TABLE_COLUMNS]


# ---- checks -----------------------------------------------------------------
def check_environment_table(table, plot_ids):
    """Structural and range checks; prints non-missing counts per column."""
    assert table["plot_id"].is_unique, "one row per plot expected"
    assert set(table["plot_id"]) == set(plot_ids), "plot ids differ from forecast table"
    ph_cols = [soil_column("phh2o", d) for d in SOIL_DEPTHS]
    texture_cols = [c for c in SOIL_COLUMNS if c not in ph_cols]
    ranges = {"slope_deg": (0, 90),
              **{c: (2, 11) for c in ph_cols}, **{c: (0, 100) for c in texture_cols}}
    for col, (lo, hi) in ranges.items():
        v = table[col].dropna()
        n_bad = int(((v < lo) | (v > hi)).sum())
        if n_bad:
            warnings.warn(f"{col}: {n_bad} values outside [{lo}, {hi}]")
    for depth in SOIL_DEPTHS:
        cols = [soil_column(p, depth) for p in ("clay", "silt", "sand")]
        total = table[cols].sum(axis=1, min_count=3).dropna()
        n_off = int(((total - 100).abs() > 2).sum())
        if n_off:
            warnings.warn(f"{depth}: clay + silt + sand ≠ 100 ± 2 % for {n_off} plots")
    print("Non-missing values per column:")
    print(table.notna().sum().to_string())
