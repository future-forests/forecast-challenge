"""
Plot ids, plot → INSPIRE cell, and the no-coordinates check (nbi/plot_locations.py).
All coordinates here are made up; nothing is read from data/.
"""
import numpy as np
import pandas as pd
import pytest

from common.coordinate_systems import INSPIRE_CELL_M, INSPIRE_CRS, PLOT_CRS, inspire_cell_code, transformer
from nbi.plot_locations import assert_no_coordinates, load_plot_ids, load_plot_locations


# ---- no-coordinates check ------------------------------------------------------------
@pytest.mark.parametrize("column", ["lat", "lon", " Longitude ", "X", "y_rd", "northing",
                                    "geometry", "INSPIRE grid"])
def test_coordinate_columns_are_refused(column):
    with pytest.raises(ValueError, match="Coordinate columns"):
        assert_no_coordinates(pd.DataFrame(columns=["plot_id", column]))


def test_published_location_columns_pass():
    assert_no_coordinates(pd.DataFrame(columns=["plot_id", "inspire_1km_cell"]))


# ---- plot ids ------------------------------------------------------------------------
def test_load_plot_ids(tmp_path):
    path = tmp_path / "nbi_forecast.csv"
    path.write_text("plot_id,survey\n7220,NBI6\n10476,NBI6\n7220,NBI7\n4952,NBI6\n")
    assert load_plot_ids(path) == ["4952", "7220", "10476"]


# ---- plot locations ----------------------------------------------------------------------
@pytest.fixture
def workbook(tmp_path):
    """Made-up coordinates workbook."""
    path = tmp_path / "coordinates.xlsx"
    xy = pd.DataFrame({"plotnummer": [1001, 91005],
                       "x": [155_000.0, 120_300.0],
                       "y": [463_000.0, 480_700.0]})
    xy.to_excel(path, sheet_name="plotdata", index=False)
    return path


def cell_of(x, y):
    """Lower-left corner of the INSPIRE 1 km cell holding (x, y) in RD New."""
    e, n = transformer(PLOT_CRS, INSPIRE_CRS).transform(x, y)
    return tuple(np.floor(v / INSPIRE_CELL_M) * INSPIRE_CELL_M for v in (e, n))


def test_plot_locations(workbook):
    # 1001 and 91005 have coordinates; 5005 has none.
    loc = load_plot_locations(["1001", "91005", "5005"], workbook)
    assert loc["inspire_1km_cell"].notna().tolist() == [True, True, False]
    assert loc.loc["5005"].isna().all()

    e, n = cell_of(155_000.0, 463_000.0)
    assert loc.loc["1001", "inspire_1km_cell"] == inspire_cell_code(e, n)
    assert (loc.loc["1001", "cell_e"], loc.loc["1001", "cell_n"]) == (e, n)
    # x, y are the centre of the 1 km cell, never the plot itself (the
    # round trip RD New → ETRS89-LAEA → RD New is exact to < 1 mm).
    x, y = loc.loc["1001", "x"], loc.loc["1001", "y"]
    ce, cn = transformer(PLOT_CRS, INSPIRE_CRS).transform(x, y)
    assert (ce, cn) == pytest.approx((e + 500, n + 500), abs=0.01)
    assert x != pytest.approx(155_000.0, abs=1.0)

