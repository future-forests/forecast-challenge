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

import numpy as np
import pandas as pd

from common.coordinate_systems import INSPIRE_CELL_M, INSPIRE_CRS, PLOT_CRS, inspire_cell_code, transformer
from nbi.inventory import normalize_id, plot_id_sort_key
from common.paths import FORECAST_TABLE, PLOT_COORDINATES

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
    """Plot ids of the forecast table (NBI7 ids), sorted numerically."""
    ids = pd.read_csv(path, usecols=["plot_id"], dtype={"plot_id": str})["plot_id"]
    return sorted(ids.unique(), key=plot_id_sort_key)


def load_plot_locations(plot_ids, coordinates_path=PLOT_COORDINATES):
    """
    INSPIRE 1 km cell of each plot, indexed by plot_id.

    Coordinates exist for NBI7 plots, and every plot id of the forecast table
    is an NBI7 id (NBI6 rows of replaced plots carry the replacement id). A
    plot without coordinates gets NA in every column.

    The exact plot centre does not leave this function. Columns:
      inspire_1km_cell   EEA cell code, e.g. 1kmE3960N3200
      cell_e, cell_n     lower-left corner of the cell, EPSG:3035 (m)
      x, y               centre of the cell, RD New (m), for the climate cells
    """
    xy = pd.read_excel(coordinates_path, sheet_name="plotdata",
                       usecols=["plotnummer", "x", "y"])
    xy["plotnummer"] = xy["plotnummer"].map(normalize_id)
    xy = xy.set_index("plotnummer")[["x", "y"]]

    loc = pd.DataFrame(index=pd.Index(plot_ids, name="plot_id"))
    has = loc.index.isin(xy.index)
    loc["x"], loc["y"] = np.nan, np.nan
    loc.loc[has, "x"] = xy.loc[loc.index[has], "x"].to_numpy()
    loc.loc[has, "y"] = xy.loc[loc.index[has], "y"].to_numpy()
    print(f"Locations: {int(has.sum())} of {len(loc)} plots, "
          f"{int((~has).sum())} without location")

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
    return loc[["inspire_1km_cell", "cell_e", "cell_n", "x", "y"]]
