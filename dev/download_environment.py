###############################################################################
######  Download the terrain (ASTER GDEM v3) and soil (SoilGrids 2.0)    ######
######  rasters used by environment_to_forcing_table.py                  ######
###############################################################################
#
# Every request covers a fixed box around the Netherlands (BOX), never plot
# locations, so no information about the plots leaves this machine.
#
# ASTER GDEM v3 (NASA LP DAAC) needs a free NASA Earthdata login. Give it either
#   - in ~/.netrc:  machine urs.earthdata.nasa.gov login <user> password <password>
#     (chmod 600 ~/.netrc), or
#   - as a token in the environment variable EARTHDATA_TOKEN
#     (Earthdata profile → Generate Token).
# No credential is printed or stored by this script.
#
# SoilGrids 2.0 (ISRIC) is open. Each layer is cut from the global VRT at
# files.isric.org to the box, on its own grid (no resampling).
#
# Output (gitignored, under data/environment/)
# ------
#   aster_gdem_v3/ASTGTMV003_<tile>_dem.tif     1° tiles of the box (tiles over sea do not exist)
#   soilgrids/<prop>/<prop>_<depth>_mean.tif    clay silt sand phh2o, 6 depths
#   soilgrids/wrb/MostProbable.tif + MostProbable.rat.json
#
# Files that exist are skipped.
#
# Usage
# -----
#   uv run python download_environment.py                    # ASTER and SoilGrids
#   uv run python download_environment.py --only soilgrids
#

import argparse
import os
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.warp import transform_bounds
from rasterio.windows import Window

from common.coordinate_systems import WGS84
from environment.sources import SOIL_DEPTHS, SOIL_PROPERTIES, SOIL_STATISTIC, aster_tile_name
from common.paths import (
    ASTER_SUBDIR,
    ENVIRONMENT_DIR,
    SOILGRIDS_SUBDIR,
    SOILGRIDS_WRB_LEGEND,
    SOILGRIDS_WRB_RASTER,
    aster_tile_file,
    soilgrids_layer_file,
)

# West, South, East, North (degrees, WGS84): the Netherlands with a margin.
BOX = (3.2, 50.7, 7.3, 53.6)

# ---- ASTER GDEM v3 ------------------------------------------------------------
ASTER_URL = ("https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/"
             "ASTGTM.003/ASTGTMV003_{tile}_dem.tif")

# ---- SoilGrids 2.0 ------------------------------------------------------------
# Remote layers have the same names as the local files, with .vrt instead of .tif.
SOILGRIDS_URL = "https://files.isric.org/soilgrids/latest/data"


# ---- ASTER ------------------------------------------------------------------
def aster_tiles(box=BOX):
    """Names of the 1° ASTER tiles overlapping the box, e.g. N52E005."""
    w, s, e, n = box
    return [aster_tile_name(la, lo)
            for la in range(int(np.floor(s)), int(np.ceil(n)))
            for lo in range(int(np.floor(w)), int(np.ceil(e)))]


def earthdata_session():
    """requests session that logs in to NASA Earthdata (token or ~/.netrc)."""
    session = requests.Session()  # trust_env: ~/.netrc is used on the login redirect
    token = os.environ.get("EARTHDATA_TOKEN")
    if token:
        session.headers["Authorization"] = f"Bearer {token}"
    return session


def download_aster(out_dir, box=BOX):
    out_dir = Path(out_dir) / ASTER_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)
    session = earthdata_session()
    for tile in aster_tiles(box):
        target = aster_tile_file(out_dir, tile)
        if target.exists():
            continue
        r = session.get(ASTER_URL.format(tile=tile), stream=True, timeout=300)
        if r.status_code == 404:
            print(f"  {tile}: no tile (sea)")
            continue
        if r.status_code in (401, 403) or "urs.earthdata.nasa.gov" in r.url:
            raise SystemExit("ASTER: Earthdata login failed; set up ~/.netrc or EARTHDATA_TOKEN "
                             "(see the header of this script)")
        r.raise_for_status()
        part = target.with_name(target.name + ".part")
        with open(part, "wb") as f:
            for block in r.iter_content(1 << 20):
                f.write(block)
        os.replace(part, target)
        print(f"  {target.name}")


# ---- SoilGrids --------------------------------------------------------------
def cut_vrt(url, target, box=BOX):
    """Cut a global (remote) raster to the box on its own grid and write a GeoTIFF."""
    with rasterio.open(f"/vsicurl/{url}") as src:
        w, s, e, n = transform_bounds(WGS84, src.crs, *box, densify_pts=21)
        inv = ~src.transform
        cols, rows = zip(*(inv * xy for xy in ((w, n), (e, n), (w, s), (e, s))))
        # gdal_translate -projwin convention: offset floored, size rounded
        c0, r0 = int(np.floor(min(cols) + 0.001)), int(np.floor(min(rows) + 0.001))
        width = int(np.floor(max(cols) - min(cols) + 0.5))
        height = int(np.floor(max(rows) - min(rows) + 0.5))
        window = Window(c0, r0, width, height)
        data = src.read(1, window=window)
        profile = {"driver": "GTiff", "height": data.shape[0], "width": data.shape[1],
                   "count": 1, "dtype": data.dtype, "crs": src.crs,
                   "transform": src.window_transform(window), "nodata": src.nodata,
                   "compress": "deflate", "tiled": True}
        tags = {**src.tags(), "source": url}
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    with rasterio.open(part, "w", **profile) as dst:
        dst.write(data, 1)
        dst.update_tags(**tags)
    os.replace(part, target)
    print(f"  {target.name} {data.shape[1]} × {data.shape[0]}")


def download_soilgrids(out_dir, box=BOX):
    out_dir = Path(out_dir) / SOILGRIDS_SUBDIR
    for prop in SOIL_PROPERTIES:
        for depth in SOIL_DEPTHS:
            target = soilgrids_layer_file(out_dir, prop, depth, SOIL_STATISTIC)
            if not target.exists():
                cut_vrt(f"{SOILGRIDS_URL}/{prop}/{target.stem}.vrt", target, box)
    target = out_dir / SOILGRIDS_WRB_RASTER
    if not target.exists():
        cut_vrt(f"{SOILGRIDS_URL}/{SOILGRIDS_WRB_RASTER.removesuffix('.tif')}.vrt", target, box)
    legend = out_dir / SOILGRIDS_WRB_LEGEND
    if not legend.exists():
        r = requests.get(f"{SOILGRIDS_URL}/{SOILGRIDS_WRB_LEGEND}", timeout=60)
        r.raise_for_status()
        legend.write_bytes(r.content)
        print(f"  {legend.name}")


# %% (In Jupyter debug, don't run this cell)
def main(argv=None):
    parser = argparse.ArgumentParser(description="Download ASTER GDEM v3 and SoilGrids 2.0 for the Netherlands.")
    parser.add_argument("--dir", default=str(ENVIRONMENT_DIR), help=f"output folder (default {ENVIRONMENT_DIR})")
    parser.add_argument("--only", choices=("aster", "soilgrids"), help="download one dataset only")
    args = parser.parse_args(argv)
    if args.only in (None, "soilgrids"):
        print("SoilGrids 2.0")
        download_soilgrids(args.dir)
    if args.only in (None, "aster"):
        print("ASTER GDEM v3")
        download_aster(args.dir)


# %%
if __name__ == "__main__":
    main()
