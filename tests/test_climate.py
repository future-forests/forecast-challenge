"""
Climate: variables and readers (climate_sources.py), cells and monthly
aggregation (climate_table.py), checks (climate_checks.py). Inputs are small
hand-made arrays.
"""
import numpy as np
import pandas as pd
import pytest

from climate_checks import check_climate_table
from climate_sources import (
    AGERA5_VARIABLES,
    ERA5_LAND_VARIABLES,
    MONTHLY,
    TABLE_COLUMNS,
    agera5_member_date,
)
from climate_table import build_climate_table, es_kpa, monthly_cells, nearest_valid_cell


# ---- variables ---------------------------------------------------------------------
def test_every_monthly_column_has_a_source():
    derived = {"hurs", "vpd", "cmi"}  # from vapour pressure, temperature, pr − pet
    era5_land = {spec[3] for spec in ERA5_LAND_VARIABLES.values()}
    used = {var for var, _ in MONTHLY.values()}
    assert used == (set(AGERA5_VARIABLES) - {"vap"}) | derived | era5_land


def test_unit_conversions():
    assert AGERA5_VARIABLES["tas"][3](273.15) == pytest.approx(0.0)  # K → °C
    assert AGERA5_VARIABLES["vap"][3](12.0) == pytest.approx(1.2)  # hPa → kPa
    assert ERA5_LAND_VARIABLES["sp"][4](101_325.0) == pytest.approx(101.325)  # Pa → kPa


@pytest.mark.parametrize("member, date", [
    ("Temperature-Air-2m-Mean-24h_C3S-glob-agric_AgERA5_20200701_final-v2.0.nc", "20200701"),
    ("readme.txt", None),
])
def test_agera5_member_date(member, date):
    assert agera5_member_date(member) == date


# ---- derived variables -------------------------------------------------------------
def test_saturation_vapour_pressure():
    assert es_kpa(0.0) == pytest.approx(0.6108)
    assert es_kpa(20.0) == pytest.approx(2.338, abs=1e-3)  # FAO-56, Annex 2, Table 2.3


# ---- plot → cell ------------------------------------------------------------------
def test_nearest_valid_cell_ties_go_south():
    # 0.1° grid; the cell at 52.1° N, 5.0° E is sea. A point on it is equally
    # far from the land cells north and south of it (11.1 km); the cell to the
    # east is 0.5° away. The southern cell wins.
    lat, lon = np.array([52.0, 52.1, 52.2]), np.array([5.0, 5.5])
    valid = np.ones((3, 2), bool)
    valid[1, 0] = False
    idx, dist = nearest_valid_cell(np.array([52.1, 52.2]), np.array([5.0, 5.5]), lat, lon, valid)
    assert np.unravel_index(idx[0], valid.shape) == (0, 0)  # south
    assert dist[0] == pytest.approx(11.12)
    assert np.unravel_index(idx[1], valid.shape) == (2, 1)  # its own cell
    assert dist[1] == 0.0


# ---- monthly aggregation ------------------------------------------------------------
def two_month_input(land_months=(202001, 202002)):
    """30 Jan – 2 Feb 2020 for one cell: two days in each month."""
    days = pd.date_range("2020-01-30", "2020-02-02", freq="D")
    daily = {var: np.full((4, 1), 1.0) for var, _ in MONTHLY.values()}
    daily.update(tas=np.array([[1.0], [3.0], [5.0], [7.0]]),
                 tasmax=np.full((4, 1), 9.0), tasmin=np.full((4, 1), -1.0),
                 pr=np.array([[1.0], [2.0], [3.0], [4.0]]))
    land = {"months": np.array(land_months),
            "ps": np.array([[101.0], [102.0]])[:len(land_months)],
            "rlds": np.array([[10.0], [20.0]])[:len(land_months)]}  # mean daily MJ m-2
    return days, daily, land


def test_monthly_sums_and_means():
    months, values = monthly_cells(*two_month_input())
    assert months.values.tolist() == [[2020, 1, 2], [2020, 2, 2]]  # year, month, n_days
    assert values["precip_sum_mm"][:, 0].tolist() == [3.0, 7.0]  # flux: sum of the days
    assert values["temp_mean_c"][:, 0].tolist() == [2.0, 6.0]  # state: mean of the days
    assert values["surface_pressure_mean_kpa"][:, 0].tolist() == [101.0, 102.0]
    assert values["longwave_radiation_sum_mj_m2"][:, 0].tolist() == [20.0, 40.0]  # mean × n_days


def test_months_without_era5_land_are_left_out(capsys):
    months, _ = monthly_cells(*two_month_input(land_months=(202001,)))
    assert months["month"].tolist() == [1]
    assert "2020-02" in capsys.readouterr().out


def two_plot_table():
    plot_cell = pd.Series([0, 0], index=["10", "9"], name="cell")
    return build_climate_table(*two_month_input(), plot_cell)


def test_climate_table():
    table = two_plot_table()
    assert list(table.columns) == TABLE_COLUMNS
    assert table["plot_id"].tolist() == ["9", "9", "10", "10"]  # numeric order
    assert not table["complete_month"].any()  # 2 of 31 / 29 days


def test_check_climate_table(capsys):
    locations = pd.DataFrame({"x": [1.0, 1.0, np.nan]}, index=["9", "10", "11"])
    check_climate_table(two_plot_table(), locations)
    assert "Incomplete months: 2020-01 (2 days), 2020-02 (2 days)" in capsys.readouterr().out


def test_check_climate_table_refuses_bad_values():
    locations = pd.DataFrame({"x": [1.0, 1.0]}, index=["9", "10"])
    table = two_plot_table()
    table.loc[0, "temp_mean_c"] = 20.0  # above the monthly mean maximum
    with pytest.raises(ValueError, match="mean temperature outside min..max"):
        check_climate_table(table, locations)
    table = two_plot_table()
    table.loc[0, "precip_sum_mm"] = -1.0
    with pytest.raises(ValueError, match="precip_sum_mm"):
        check_climate_table(table, locations)
