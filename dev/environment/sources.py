#############################################################################
######  Terrain (ASTER GDEM v3) and soil (SoilGrids 2.0): settings,    ######
######  column definitions and input files                             ######
#############################################################################
#
# Inputs are downloaded with download_environment.py (README, "Inputs") into
# data/environment/ (gitignored). Column definitions and units: zenodo/README.md;
# methods and NA rules: README.md, "Environmental table".
#

import json
from pathlib import Path

import numpy as np

from common.paths import ASTER_TILE_PREFIX, ASTER_TILE_SUFFIX, SOILGRIDS_WRB_LEGEND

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


# ---- columns of the environment table ----------------------------------------
def soil_column(prop, depth):
    """clay, 0-5cm → clay_0_5cm_pct; phh2o, 0-5cm → ph_h2o_0_5cm."""
    name, unit, _ = SOIL_PROPERTIES[prop]
    col = f"{name}_{depth.replace('-', '_')}"
    return f"{col}_{unit}" if unit else col


SOIL_COLUMNS = [soil_column(p, d) for p in SOIL_PROPERTIES for d in SOIL_DEPTHS]

# Soil keeps the SoilGrids precision (0.1 % texture, 0.1 pH unit).
ROUNDING = {"elevation_m": 0, "slope_deg": 1, **{c: 1 for c in SOIL_COLUMNS}}

TABLE_COLUMNS = ["plot_id", "location_plot_id", "inspire_1km_cell", "elevation_m",
                 "slope_deg", "soil_wrb_group", *SOIL_COLUMNS]


# ---- input files ----------------------------------------------------------------
def aster_tile_name(lat, lon):
    """ASTER GDEM v3 tile holding (lat, lon), e.g. N52E005."""
    la, lo = int(np.floor(lat)), int(np.floor(lon))
    return f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def aster_tile_paths(aster_dir):
    """{tile name: path} of the ASTER tiles in aster_dir (file names in any case)."""
    paths = {}
    for p in Path(aster_dir).glob("*"):
        name = p.name.upper()
        if name.startswith(ASTER_TILE_PREFIX.upper()) and name.endswith(ASTER_TILE_SUFFIX.upper()):
            paths[name.split("_")[1]] = p
    return paths


def load_wrb_legend(soilgrids_dir):
    """SoilGrids WRB legend: {class number as text: reference soil group}."""
    return json.loads((Path(soilgrids_dir) / SOILGRIDS_WRB_LEGEND).read_text())
