"""Checks of the forecast table (forecast/checks.py) and its figures (forecast/figures.py)."""
import numpy as np
import pandas as pd
import pytest

from forecast.figures import DISTRIBUTION_GROUPS, plot_numeric_distributions
from forecast.checks import (
    assert_dynamics_na_for_nbi6,
    assert_zero_stem_rows_hold_removals,
    check_forecast_table,
)
from nbi.inventory import DYNAMIC_COLUMNS, TABLE_COLUMNS


def small_table():
    """Two rows of one plot, NBI6 and NBI7, with dynamics only on NBI7."""
    table = pd.DataFrame({c: [np.nan, np.nan] for c in TABLE_COLUMNS})
    table["plot_id"] = ["1", "1"]
    table["survey"] = ["NBI6", "NBI7"]
    table["species_code"] = ["FS", "FS"]
    table["year"] = pd.array([2013, 2019], dtype="Int64")
    table["n_stems_patch"] = [10, 12]
    table.loc[1, DYNAMIC_COLUMNS] = 1.0
    return table


def test_dynamics_na_for_nbi6_passes():
    assert_dynamics_na_for_nbi6(small_table())


def test_dynamics_on_an_nbi6_row_are_refused():
    table = small_table()
    table.loc[0, "recruitment_stems_ha"] = 0.0  # 0 is not NA
    with pytest.raises(ValueError, match="recruitment_stems_ha"):
        assert_dynamics_na_for_nbi6(table)


def test_zero_stem_row_with_harvest_passes():
    table = small_table().assign(permanent=True)
    table.loc[1, ["n_stems_patch", "harvest_stems_patch", "mortality_stems_patch"]] = [0, 2, 0]
    assert_zero_stem_rows_hold_removals(table)


@pytest.mark.parametrize("row, survey, permanent, removed", [
    (1, "NBI7", True, [0, 0]),  # nothing removed: the row should not exist
    (1, "NBI7", False, [2, 0]),  # not permanent: no dynamics
    (0, "NBI6", True, [np.nan, np.nan]),  # NBI6 rows always have living stems
])
def test_zero_stem_rows_without_removals_are_refused(row, survey, permanent, removed):
    table = small_table().assign(permanent=permanent)
    table.loc[row, ["survey", "n_stems_patch"]] = [survey, 0]
    table.loc[row, ["harvest_stems_patch", "mortality_stems_patch"]] = removed
    with pytest.raises(ValueError, match="0 stems but no harvest or mortality"):
        assert_zero_stem_rows_hold_removals(table)


def test_check_refuses_coordinates_before_writing_figures(tmp_path):
    table = small_table().assign(lat=52.1)
    with pytest.raises(ValueError, match="Coordinate columns"):
        check_forecast_table(table, figures_dir=tmp_path / "checks")
    assert not (tmp_path / "checks").exists()


def test_check_writes_one_figure_per_group(tmp_path):
    check_forecast_table(small_table(), figures_dir=tmp_path)
    expected = {f"dist_{stem}.png" for stem, _, _ in DISTRIBUTION_GROUPS}
    assert {p.name for p in tmp_path.iterdir()} == expected
    assert len(expected) == 9


def test_figure_columns_exist_in_the_table():
    columns = {col for _, _, panels in DISTRIBUTION_GROUPS for _, col, _ in panels}
    assert columns <= set(TABLE_COLUMNS)


def test_figures_survive_empty_columns(tmp_path):
    table = small_table()
    table[DYNAMIC_COLUMNS] = np.nan  # e.g. no permanent plot at all
    plot_numeric_distributions(table, tmp_path)
    assert len(list(tmp_path.glob("dist_*.png"))) == 9
