#############################################################################
######  Environment table methods: raster sampling, terrain (elevation,######
######  Horn slope) and soil means over each INSPIRE 1 km cell         ######
#############################################################################
#
# Every forcing is a mean over the INSPIRE 1 km cell of the plot
# (plot_locations.load_plot_locations); the exact plot centre is never used.
#

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Geod

from common.coordinate_systems import INSPIRE_CELL_M, INSPIRE_CRS, WGS84, transformer
from environment.sources import (
    ASTER_NODATA,
    ROUNDING,
    SOIL_COLUMNS,
    SOIL_DEPTHS,
    SOIL_PROPERTIES,
    SOIL_SAMPLES,
    SOIL_STATISTIC,
    TABLE_COLUMNS,
    TERRAIN_CHUNK_CELLS,
    TERRAIN_SAMPLES,
    TERRAIN_SPACING_M,
    aster_tile_name,
    aster_tile_paths,
    load_wrb_legend,
    soil_column,
)
from common.paths import ASTER_DIR, SOILGRIDS_DIR, SOILGRIDS_WRB_RASTER, soilgrids_layer_file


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
def sample_points(path, x, y, src_crs=INSPIRE_CRS):
    """
    Raster value of the cell holding each point (x, y in src_crs, metres);
    NaN on no data or outside the raster.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    values = np.full(x.shape, np.nan)
    with rasterio.open(path) as src:
        px, py = transformer(src_crs, src.crs).transform(x, y)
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
def sample_dem_bilinear(lat, lon, aster_dir=ASTER_DIR):
    """Bilinear ASTER elevation (m) at WGS84 points; NaN on voids or no tile."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    z = np.full(lat.shape, np.nan)
    tiles = aster_tile_paths(aster_dir)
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


def terrain_cell_means(cell_e, cell_n, aster_dir=ASTER_DIR, k=TERRAIN_SAMPLES):
    """Mean elevation (m) and mean slope (°) over each 1 km cell."""
    cell_e, cell_n = np.asarray(cell_e, float), np.asarray(cell_n, float)
    elev = np.full(len(cell_e), np.nan)
    slope = np.full(len(cell_e), np.nan)
    to_wgs = transformer(INSPIRE_CRS, WGS84)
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


# ---- build table ------------------------------------------------------------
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
    legend = load_wrb_legend(soilgrids_dir)
    wrb = _row_mode(sample_points(soilgrids_dir / SOILGRIDS_WRB_RASTER, e, n))
    per_cell["soil_wrb_group"] = pd.array(
        [legend.get(str(int(v))) if np.isfinite(v) else pd.NA for v in wrb],
        dtype="string")
    for prop, (_, _, divisor) in SOIL_PROPERTIES.items():
        for depth in SOIL_DEPTHS:
            col = soil_column(prop, depth)
            path = soilgrids_layer_file(soilgrids_dir, prop, depth, SOIL_STATISTIC)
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
