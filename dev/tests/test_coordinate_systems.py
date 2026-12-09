"""CRS codes, transformations and INSPIRE cell codes (common/coordinate_systems.py)."""
import numpy as np
import pytest
from pyproj import CRS

from common.coordinate_systems import INSPIRE_CRS, PLOT_CRS, WGS84, inspire_cell_code, transformer


def test_rd_new_origin_to_wgs84():
    # Origin of RD New (Amersfoort, x = 155,000 m, y = 463,000 m); official
    # ETRS89 position 52.15517440° N, 5.38720621° E (RDNAPTRANS). Without the
    # Dutch correction grid pyproj is within about 1 m (1e-5°).
    lon, lat = transformer(PLOT_CRS, WGS84).transform(155_000, 463_000)
    assert lon == pytest.approx(5.38720621, abs=1e-5)
    assert lat == pytest.approx(52.15517440, abs=1e-5)


def test_inspire_projection_centre():
    # ETRS89-LAEA is centred on 52° N, 10° E with false easting / northing
    # 4,321,000 / 3,210,000 m. Input and output are (x, y) = (lon, lat) order.
    e, n = transformer(WGS84, INSPIRE_CRS).transform(10.0, 52.0)
    assert (e, n) == pytest.approx((4_321_000.0, 3_210_000.0), abs=1e-6)


def test_round_trip_rd_inspire_rd():
    x = np.array([155_000.0, 120_000.0, 250_000.0])
    y = np.array([463_000.0, 480_000.0, 590_000.0])
    e, n = transformer(PLOT_CRS, INSPIRE_CRS).transform(x, y)
    x2, y2 = transformer(INSPIRE_CRS, PLOT_CRS).transform(e, n)
    np.testing.assert_allclose(x2, x, atol=1e-6)
    np.testing.assert_allclose(y2, y, atol=1e-6)


def test_transformer_accepts_crs_objects():
    # sample_points passes the raster's CRS object, not an "EPSG:…" string.
    a = transformer(CRS.from_epsg(3035), WGS84).transform(4_321_000.0, 3_210_000.0)
    b = transformer(INSPIRE_CRS, WGS84).transform(4_321_000.0, 3_210_000.0)
    assert a == b


@pytest.mark.parametrize("cell_e, cell_n, code", [
    (3_960_000.0, 3_200_000.0, "1kmE3960N3200"),
    (3_960_999.9, 3_200_500.0, "1kmE3960N3200"),  # any point of the cell: lower-left km
    (4_012_000.0, 3_098_000.0, "1kmE4012N3098"),
])
def test_inspire_cell_code(cell_e, cell_n, code):
    assert inspire_cell_code(cell_e, cell_n) == code
