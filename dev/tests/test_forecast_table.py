"""
Worked examples of the forecast-table methods (forecast/table.py): small
hand-made inputs whose answer can be worked out on paper.
"""
import math

import numpy as np
import pandas as pd
import pytest

from forecast.table import (
    add_patch_copies,
    aggregate_dbh_growth,
    aggregate_harvest_mortality,
    aggregate_recruitment,
    aggregate_species_state,
    build_forecast_table,
    copies_on_patch,
)
from nbi.inventory import (
    DYNAMIC_COLUMNS,
    REFERENCE_AREA_HA,
    TABLE_COLUMNS,
    load_nbi6_plots,
    load_nbi6_trees,
    load_nbi7_plots,
    load_nbi7_trees,
    load_permanent_plots,
)


def stems_per_ha(radius_m):
    """NBI expansion factor of a tree on a full circle of radius_m."""
    return 10_000 / (math.pi * radius_m**2)


def trees(survey, rows, columns=("plot_id", "tree_number", "species_code", "diameter_mm",
                                 "tree_class", "distance_m", "stems_per_ha", "is_living")):
    """Hand-made trees in the common schema of nbi_inventory."""
    df = pd.DataFrame(rows, columns=list(columns))
    df.insert(0, "survey", survey)
    return df


# ---- plot-size standardisation ------------------------------------------------
def test_reference_patch_is_the_20_m_circle():
    assert REFERENCE_AREA_HA == pytest.approx(0.125664, abs=1e-6)


def test_largest_remainder_on_a_15_m_plot():
    # 3 living trees on a 15 m circle: each stands for (20/15)² = 1.78 trees on
    # the 20 m patch, 5.33 in total. Per-tree rounding would give 2 + 2 + 2 = 6
    # (+12 %); the largest-remainder method gives 5. The remainders are equal,
    # so the extra copies go to the first trees in file order.
    # A 4th tree outside the circle (stems_per_ha = 0) gets no copy.
    sph = stems_per_ha(15)
    df = pd.DataFrame({"plot_id": ["1"] * 4, "species_code": ["FS"] * 4,
                       "stems_per_ha": [sph, sph, sph, 0.0], "is_living": [True] * 4})
    assert copies_on_patch(df).tolist() == [2, 2, 1, 0]


def test_rounding_groups_are_plot_and_species():
    # Two species with one tree each on a 15 m plot: each group rounds 1.78 → 2.
    sph = stems_per_ha(15)
    df = pd.DataFrame({"plot_id": ["1", "1"], "species_code": ["FS", "QR"],
                       "stems_per_ha": [sph, sph], "is_living": [True, True]})
    assert copies_on_patch(df).tolist() == [2, 2]


def test_non_living_trees_are_rounded_one_by_one():
    # 7 m circle: (20/7)² = 8.16 → 8 copies each, no largest remainder.
    sph = stems_per_ha(7)
    df = pd.DataFrame({"plot_id": ["1", "1"], "species_code": ["FS", "FS"],
                       "stems_per_ha": [sph, np.nan], "is_living": [False, False]})
    assert copies_on_patch(df).tolist() == [8, 0]


def test_add_patch_copies_adds_a_column_and_keeps_the_input():
    t = trees("NBI6", [("1", "1", "FS", 200, 1, 5.0, stems_per_ha(20), True)])
    out = add_patch_copies(t)
    assert out["n_copies"].tolist() == [1]  # 20 m circle = the patch: 1 copy
    assert "n_copies" not in t.columns


# ---- state ----------------------------------------------------------------------
def test_species_state():
    # Two living FS trees with 2 and 1 copies (DBH 20 and 30 cm); a tree with
    # 0 copies and a dead tree are left out.
    t = trees("NBI7", [
        ("1", "1", "FS", 200, 1, 2.0, 0, True),
        ("1", "2", "FS", 300, 1, 3.0, 0, True),
        ("1", "3", "FS", 400, 1, 25.0, 0, True),
        ("1", "4", "FS", 500, 5, 4.0, 0, False),
    ]).assign(n_copies=[2, 1, 0, 3])
    row = aggregate_species_state(t).iloc[0]
    assert row["n_stems_patch"] == 3
    assert (row["dbh_min_cm"], row["dbh_max_cm"]) == (20.0, 30.0)
    assert row["dbh_mean_cm"] == pytest.approx((2 * 20 + 30) / 3)
    # Basal area: π (2 × 0.10² + 0.15²) m² on π × 20² m² → 0.0425 / 0.04 = 1.0625 m²/ha
    assert row["basal_area_m2_ha"] == pytest.approx(1.0625)


# ---- dynamics -------------------------------------------------------------------
def test_dbh_growth_of_survivors():
    # Plot 1 is permanent: trees 1 and 2 survive; tree 3 was dead in NBI6 (class 4);
    # tree 4 is new. Plot 2 is not permanent: its trees are never matched.
    nbi6 = trees("NBI6", [
        ("1", "1", "FS", 200, 1, 2.0, 0, True),
        ("1", "2", "FS", 250, 1, 3.0, 0, True),
        ("1", "3", "QR", 300, 4, 4.0, 0, False),
        ("2", "1", "FS", 200, 1, 2.0, 0, True),
    ]).assign(n_copies=[1, 1, 1, 1])
    nbi7 = trees("NBI7", [
        ("1", "1", "FS", 230, 1, 2.0, 0, True),
        ("1", "2", "FS", 260, 1, 3.0, 0, True),
        ("1", "3", "QR", 320, 1, 4.0, 0, True),
        ("1", "4", "FS", 100, 1, 5.0, 0, True),
        ("2", "1", "FS", 260, 1, 2.0, 0, True),
    ]).assign(n_copies=[2, 1, 1, 1, 1])
    out = aggregate_dbh_growth(nbi6, nbi7, permanent={"1"})
    assert out[["plot_id", "species_code"]].values.tolist() == [["1", "FS"]]
    row = out.iloc[0]
    assert (row["dbh_growth_min_cm"], row["dbh_growth_max_cm"]) == (1.0, 3.0)
    assert row["dbh_growth_mean_cm"] == pytest.approx((2 * 3.0 + 1 * 1.0) / 3)  # NBI7 copies


def test_recruitment():
    # Plot 1: NBI6 circle 10 m, NBI7 circle 15 m, full circles. Only the 10 m
    # circle counts: one new FS tree at 8 m is a recruit, one at 12 m is not.
    # Tree 9 was tallied dead and small in NBI6: not a recruit either.
    # QR has only a survivor: recruitment 0.
    # Plot 2: both circles 10 m, half of it forest: area = π 10² / 2.
    # Plot 3: NBI6 radius missing: NA.
    nbi6 = trees("NBI6", [
        ("1", "1", "QR", 300, 1, 5.0, 0, True),
        ("1", "9", "FS", 30, 4, 3.0, 0, False),
    ])
    nbi7 = trees("NBI7", [
        ("1", "1", "QR", 320, 1, 5.0, 0, True),
        ("1", "2", "FS", 60, 1, 8.0, 0, True),
        ("1", "3", "FS", 60, 1, 12.0, 0, True),
        ("1", "9", "FS", 60, 1, 3.0, 0, True),
        ("2", "1", "FS", 60, 1, 4.0, 0, True),
        ("3", "1", "FS", 60, 1, 4.0, 0, True),
    ])
    plots = pd.DataFrame({
        "survey": ["NBI6", "NBI7", "NBI6", "NBI7", "NBI6", "NBI7"],
        "plot_id": ["1", "1", "2", "2", "3", "3"],
        "radius_m": [10.0, 15.0, 10.0, 10.0, np.nan, 10.0],
        "plot_area_ha": [math.pi * 10**2 / 1e4, math.pi * 15**2 / 1e4,
                         math.pi * 10**2 / 1e4, math.pi * 10**2 / 2 / 1e4,
                         np.nan, math.pi * 10**2 / 1e4],
    })
    out = aggregate_recruitment(nbi6, nbi7, plots, permanent={"1", "2", "3"})
    rec = out.set_index(["plot_id", "species_code"])["recruitment_stems_ha"]
    assert rec["1", "FS"] == pytest.approx(1 / (math.pi * 10**2 / 1e4))  # 31.8 stems/ha
    assert rec["1", "QR"] == 0
    assert rec["2", "FS"] == pytest.approx(1 / (math.pi * 10**2 / 2 / 1e4))  # 63.7 stems/ha
    assert np.isnan(rec["3", "FS"])


def test_harvest_and_mortality():
    # Plot 1, NBI6-living trees with their NBI6 copies:
    #   1: fate 1 (felled)            → harvest 2
    #   2: fate 8 (windthrow)         → mortality 3
    #   3: NBI7 class 5 (standing dead) → mortality 1
    #   4: NBI7 class 6 (broken stem)  → not counted
    #   5: fate 1, but dead in NBI6    → not counted
    # Plot 2 is permanent without events: 0, not NA.
    nbi6 = trees("NBI6", [
        ("1", "1", "FS", 200, 1, 2.0, 0, True),
        ("1", "2", "FS", 200, 1, 2.0, 0, True),
        ("1", "3", "FS", 200, 1, 2.0, 0, True),
        ("1", "4", "FS", 200, 1, 2.0, 0, True),
        ("1", "5", "FS", 200, 4, 2.0, 0, False),
    ]).assign(n_copies=[2, 3, 1, 1, 4])
    nbi7 = trees("NBI7", [
        ("1", "1", "FS", 200, 1, 2.0, 0, False),
        ("1", "2", "FS", 200, 7, 2.0, 0, False),
        ("1", "3", "FS", 200, 5, 2.0, 0, False),
        ("1", "4", "FS", 200, 6, 2.0, 0, False),
        ("1", "5", "FS", 200, 1, 2.0, 0, False),
    ]).assign(harvest_status=pd.array([1, 8, pd.NA, pd.NA, 1], dtype="Int64"),
              tree_class=pd.array([1, 7, 5, 6, 1], dtype="Int64"))
    out = aggregate_harvest_mortality(nbi6, nbi7, permanent={"1", "2"}).set_index("plot_id")
    assert out.loc["1"].tolist() == [2, 4]
    assert out.loc["2"].tolist() == [0, 0]


def test_a_tree_cannot_be_both_harvested_and_dead():
    nbi6 = trees("NBI6", [("1", "1", "FS", 200, 1, 2.0, 0, True)]).assign(n_copies=[1])
    nbi7 = trees("NBI7", [("1", "1", "FS", 200, 5, 2.0, 0, False)]).assign(
        harvest_status=pd.array([1], dtype="Int64"), tree_class=pd.array([5], dtype="Int64"))
    with pytest.raises(ValueError, match="both harvested and dead"):
        aggregate_harvest_mortality(nbi6, nbi7, permanent={"1"})


# ---- table assembly (sample of the real exports) -----------------------------------
@pytest.fixture
def sample_table(nbi_sample):
    nbi6 = add_patch_copies(load_nbi6_trees(nbi_sample / "NBI6_boomgegevens.csv"))
    nbi7 = add_patch_copies(load_nbi7_trees(nbi_sample / "NBI7_boomgegevens.csv"))
    plots = pd.concat([load_nbi6_plots(nbi_sample / "NBI6_plotmetingen.csv"),
                       load_nbi7_plots(nbi_sample / "NBI7_plotmetingen.csv")], ignore_index=True)
    permanent = load_permanent_plots(nbi_sample / "NBI6_NBI7_permanent.csv")
    return build_forecast_table(nbi6, nbi7, plots, permanent), permanent


def test_table_structure(sample_table):
    table, _ = sample_table
    assert list(table.columns) == TABLE_COLUMNS
    assert not table.duplicated(["plot_id", "survey", "species_code"]).any()
    ids = table["plot_id"].drop_duplicates().tolist()
    assert ids == sorted(ids, key=int)  # numeric order: 4952 before 10476
    for col in ("year", "harvest_stems_patch", "mortality_stems_patch"):
        assert str(table[col].dtype) == "Int64"


def test_dynamics_only_on_nbi7_rows_of_permanent_plots(sample_table):
    table, permanent = sample_table
    has_dynamics = (table["survey"] == "NBI7") & table["plot_id"].isin(permanent)
    assert table.loc[~has_dynamics, DYNAMIC_COLUMNS].isna().all().all()
    # harvest / mortality are never NA on NBI7 rows of permanent plots
    events = table.loc[has_dynamics, ["harvest_stems_patch", "mortality_stems_patch"]]
    assert events.notna().all().all()
    assert table["permanent"].tolist() == table["plot_id"].isin(permanent).tolist()
