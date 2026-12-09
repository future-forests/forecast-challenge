#############################################################################
######  Plot locations: plot ids of the forecast table, confidential   ######
######  coordinates → INSPIRE 1 km cell, and the no-coordinates check  ######
#############################################################################
#
# Plot locations are read from data/NBI7_coordinates.xlsx (RD New,
# EPSG:28992) and immediately reduced to the INSPIRE 1 km × 1 km grid cell
# (ETRS89-LAEA, EPSG:3035) that holds the plot. The exact plot centre never
# leaves load_plot_locations. Every table is checked with
# assert_no_coordinates before it is written.
#

import warnings

import numpy as np
import pandas as pd

from common.coordinate_systems import INSPIRE_CELL_M, INSPIRE_CRS, PLOT_CRS, inspire_cell_code, transformer
from nbi.inventory import load_replacement_plots, normalize_id, plot_id_sort_key
from common.paths import FORECAST_TABLE, NBI7_PLOTS, PLOT_COORDINATES

# Column names that would reveal a plot location (compared lower-case, stripped).
COORDINATE_COLUMNS = frozenset(
    {"lat", "lon", "lng", "latitude", "longitude", "x", "y", "x_rd", "y_rd",
     "easting", "northing", "inspire grid", "inspire_grid", "grid", "geometry"}
)


def assert_no_coordinates(df):
    """Refuse to write any table with a location column."""
    bad = [c for c in df.columns if str(c).strip().lower() in COORDINATE_COLUMNS]
    if bad:
        raise ValueError(f"Coordinate columns must not be written: {bad}")


def load_plot_ids(path=FORECAST_TABLE):
    """Plot ids of the forecast table (NBI6 ∪ NBI7), sorted numerically."""
    ids = pd.read_csv(path, usecols=["plot_id"], dtype={"plot_id": str})["plot_id"]
    return sorted(ids.unique(), key=plot_id_sort_key)


def load_plot_locations(plot_ids, coordinates_path=PLOT_COORDINATES,
                        nbi7_plots_path=NBI7_PLOTS):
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
    xy["plotnummer"] = xy["plotnummer"].map(normalize_id)
    xy = xy.set_index("plotnummer")[["x", "y"]]

    replaced_by = load_replacement_plots(nbi7_plots_path)
    if (replaced_by.str.len() > 1).any():
        warnings.warn("Some old plot ids have several replacement plots; "
                      "the lowest replacement id is used.")
    replaced_by = replaced_by.map(lambda ids: min(ids, key=plot_id_sort_key))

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
    e, n = transformer(PLOT_CRS, INSPIRE_CRS).transform(
        loc["x"].to_numpy(float), loc["y"].to_numpy(float))
    loc["cell_e"] = np.floor(np.asarray(e) / INSPIRE_CELL_M) * INSPIRE_CELL_M
    loc["cell_n"] = np.floor(np.asarray(n) / INSPIRE_CELL_M) * INSPIRE_CELL_M
    loc["inspire_1km_cell"] = pd.array(
        [inspire_cell_code(ce, cn) if np.isfinite(ce) else pd.NA
         for ce, cn in zip(loc["cell_e"], loc["cell_n"])], dtype="string")
    half = INSPIRE_CELL_M / 2
    cx, cy = transformer(INSPIRE_CRS, PLOT_CRS).transform(
        loc["cell_e"].to_numpy() + half, loc["cell_n"].to_numpy() + half)
    loc["x"] = np.where(has, np.asarray(cx), np.nan)
    loc["y"] = np.where(has, np.asarray(cy), np.nan)
    loc.loc[~has, ["cell_e", "cell_n"]] = np.nan
    loc.loc[~has, "inspire_1km_cell"] = pd.NA
    print(f"INSPIRE 1 km cells: {loc['inspire_1km_cell'].nunique()} "
          f"for {int(has.sum())} located plots")
    return loc[["location_plot_id", "inspire_1km_cell", "cell_e", "cell_n", "x", "y"]]
