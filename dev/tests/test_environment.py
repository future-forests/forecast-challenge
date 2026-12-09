"""
Terrain and soil: settings and input files (environment/sources.py), sampling
methods (environment/table.py) and checks (environment/checks.py). Rasters are
small hand-made GeoTIFFs.
"""
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin

from common.coordinate_systems import INSPIRE_CRS, WGS84
from environment.checks import check_environment_table
from environment.sources import (
    ASTER_NODATA,
    SOIL_COLUMNS,
    TABLE_COLUMNS,
    aster_tile_name,
    aster_tile_paths,
    soil_column,
)
from environment.table import (
    _row_mode,
    cell_sample_points,
    horn_slope,
    sample_dem_bilinear,
    sample_points,
)
from common.paths import aster_tile_file


def write_raster(path, data, transform, crs, nodata=None):
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[0], width=data.shape[1],
                       count=1, dtype=data.dtype, crs=crs, transform=transform,
                       nodata=nodata) as dst:
        dst.write(data, 1)


# ---- settings and file names --------------------------------------------------------
@pytest.mark.parametrize("lat, lon, tile", [
    (52.3, 5.1, "N52E005"),
    (50.0, 3.0, "N50E003"),
    (-0.5, -70.2, "S01W071"),
])
def test_aster_tile_name(lat, lon, tile):
    assert aster_tile_name(lat, lon) == tile


def test_aster_tile_paths(tmp_path):
    for name in ("ASTGTMV003_N52E005_dem.tif", "astgtmv003_N51E004_DEM.TIF", "other.tif"):
        (tmp_path / name).touch()
    assert sorted(aster_tile_paths(tmp_path)) == ["N51E004", "N52E005"]


def test_soil_columns():
    assert soil_column("clay", "0-5cm") == "clay_0_5cm_pct"
    assert soil_column("phh2o", "100-200cm") == "ph_h2o_100_200cm"
    assert len(SOIL_COLUMNS) == 4 * 6
    assert len(TABLE_COLUMNS) == 30


# ---- sampling --------------------------------------------------------------------
def test_cell_sample_points():
    # 2 × 2 points in the cell with lower-left corner (0, 1000): centres of 500 m squares.
    e, n = cell_sample_points([0.0], [1000.0], 2)
    assert e.tolist() == [[250.0, 750.0, 250.0, 750.0]]
    assert n.tolist() == [[1250.0, 1250.0, 1750.0, 1750.0]]


def test_row_mode():
    values = np.array([[1, 2, 2, np.nan], [3, 1, 3, 1], [np.nan] * 4])
    out = _row_mode(values)
    assert out[:2].tolist() == [2.0, 1.0]  # tie between 1 and 3 → lowest
    assert np.isnan(out[2])


def test_sample_points(tmp_path):
    # 3 × 3 raster of 1 km cells in EPSG:3035, west edge 1000 m, north edge 4000 m;
    # the centre cell has no data.
    data = np.arange(1, 10, dtype=np.int16).reshape(3, 3)
    data[1, 1] = -1
    path = tmp_path / "soil.tif"
    write_raster(path, data, from_origin(1000, 4000, 1000, 1000), INSPIRE_CRS, nodata=-1)
    values = sample_points(path, [1500, 3500, 2500, 500], [3500, 1500, 2500, 500])
    assert values[:2].tolist() == [1.0, 9.0]  # north-west and south-east cells
    assert np.isnan(values[2:]).all()  # no data; outside the raster


def test_sample_dem_bilinear(tmp_path):
    # One ASTER tile N52E005 of 4 × 4 pixels (0.25°): elevation 10 m × column,
    # one void. Bilinear between pixel centres: lon 5.5 lies halfway between
    # the centres of columns 1 and 2 → 15 m.
    dem = np.tile(np.array([0, 10, 20, 30], dtype=np.int16), (4, 1))
    dem[3, 3] = ASTER_NODATA
    tile = aster_tile_file(tmp_path, "N52E005")
    write_raster(tile, dem, from_origin(5.0, 53.0, 0.25, 0.25), WGS84)
    with pytest.warns(UserWarning, match="Missing ASTER tiles"):
        z = sample_dem_bilinear([52.5, 52.01, 51.5], [5.5, 5.99, 5.5], tmp_path)
    assert z[0] == pytest.approx(15.0)
    assert np.isnan(z[1])  # next to the void
    assert np.isnan(z[2])  # tile N51E005 is missing


def test_horn_slope_of_a_plane():
    # Rows north → south, columns west → east; the ground drops 1 m every 10 m
    # towards the east, and is flat in the second stencil.
    z = np.stack([np.array([[1.0, 0.0, -1.0]] * 3), np.zeros((3, 3))])
    slope = horn_slope(z, spacing_m=10.0)
    assert slope[0] == pytest.approx(np.degrees(np.arctan(0.1)))  # 5.71°
    assert slope[1] == 0.0


# ---- checks ------------------------------------------------------------------------
def environment_table(**changes):
    table = pd.DataFrame({c: [np.nan, np.nan] for c in TABLE_COLUMNS})
    table["plot_id"] = ["1", "2"]
    table["slope_deg"] = [0.3, 1.2]
    for col in SOIL_COLUMNS:
        table[col] = 7.0 if col.startswith("ph_") else 100 / 3
    for col, values in changes.items():
        table[col] = values
    return table


def test_check_environment_table_passes(capsys):
    check_environment_table(environment_table(), ["1", "2"])
    assert "Non-missing values per column" in capsys.readouterr().out


def test_check_environment_table_structure():
    with pytest.raises(AssertionError, match="one row per plot"):
        check_environment_table(environment_table(plot_id=["1", "1"]), ["1"])
    with pytest.raises(AssertionError, match="plot ids differ"):
        check_environment_table(environment_table(), ["1", "2", "3"])


def test_check_environment_table_warns_on_ranges():
    with pytest.warns(UserWarning, match="ph_h2o_0_5cm: 1 values outside"):
        check_environment_table(environment_table(ph_h2o_0_5cm=[7.0, 12.0]), ["1", "2"])
    with pytest.warns(UserWarning, match="clay \\+ silt \\+ sand"):
        check_environment_table(environment_table(clay_0_5cm_pct=[50.0, 100 / 3]), ["1", "2"])
