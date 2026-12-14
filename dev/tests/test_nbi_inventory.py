"""NBI plot ids, survey dates, column lists and loaders (nbi/inventory.py)."""
from datetime import datetime

import pandas as pd
import pytest

from nbi.inventory import (
    DYNAMIC_COLUMNS,
    TABLE_COLUMNS,
    load_nbi6_plots,
    load_nbi6_trees,
    load_nbi7_plots,
    load_nbi7_trees,
    load_permanent_plots,
    load_replacement_plots,
    load_stand_forms,
    normalize_id,
    parse_survey_date,
    plot_id_sort_key,
    plots_surveyed_in_nbi7,
    use_replacement_ids,
)


# ---- plot and tree ids ----------------------------------------------------------
@pytest.mark.parametrize("value, expected", [
    ("1234", "1234"),
    (" 1234 ", "1234"),
    ("1234.0", "1234"),  # plot_number_old is stored like this in NBI7_plotmetingen.csv
    (1234, "1234"),  # coordinates workbook: integer ids
    (1234.0, "1234"),
    (None, ""),
    (float("nan"), ""),
    ("", ""),
    ("nan", ""),
    ("A12", "A12"),  # not a number: kept as text
])
def test_normalize_id(value, expected):
    assert normalize_id(value) == expected


def test_plot_ids_sort_by_number():
    assert sorted(["10476", "91100", "7220", "4952"], key=plot_id_sort_key) == [
        "4952", "7220", "10476", "91100"]


# ---- survey dates ---------------------------------------------------------------
@pytest.mark.parametrize("value, expected", [
    ("07/15/13 10:30:00", datetime(2013, 7, 15, 10, 30)),  # NBI6: two-digit year
    ("07/15/2019 10:30:00", datetime(2019, 7, 15, 10, 30)),  # NBI7: four-digit year
    ("2019-07-15", None),  # unknown format → None, without a message (year becomes NA)
    (None, None),
    (float("nan"), None),
])
def test_parse_survey_date(value, expected):
    assert parse_survey_date(value) == expected


# ---- column lists ---------------------------------------------------------------
def test_table_columns():
    assert len(TABLE_COLUMNS) == len(set(TABLE_COLUMNS)) == 18
    assert TABLE_COLUMNS[:2] == ["plot_id", "survey"]
    assert TABLE_COLUMNS[-6:] == DYNAMIC_COLUMNS


# ---- loaders: hand-made exports ---------------------------------------------------
TREE_COLUMNS = ["survey", "plot_id", "tree_number", "species_code", "diameter_mm",
                "tree_class", "distance_m", "stems_per_ha", "volume_increment_m3_yr",
                "is_living"]


def test_load_nbi6_trees(tmp_path):
    path = tmp_path / "NBI6_boomgegevens.csv"
    path.write_text(
        "plotnummer,boomnummer,boomsoort,boomklasse,afstand,NstamHA,diameter_mm,"
        "Bijgroei_Volume_m3\n"
        "12.0,1,FS,1,55,79.6,120,0.004\n"  # living
        "12.0,2,FS,4,60,79.6,300,\n"  # class 4 = dead in NBI6
        "12.0,3,QR,2,70,79.6,49,\n"  # below the 5 cm tally threshold
        "12.0,4,QR,,80,79.6,200,\n"  # class missing → not living
    )
    trees = load_nbi6_trees(path)
    assert list(trees.columns) == TREE_COLUMNS  # no n_copies yet: forecast_table.add_patch_copies
    assert (trees["survey"] == "NBI6").all()
    assert (trees["plot_id"] == "12").all()
    assert trees["is_living"].tolist() == [True, False, False, False]
    assert trees["distance_m"].tolist() == [5.5, 6.0, 7.0, 8.0]  # dm → m
    assert trees["volume_increment_m3_yr"].tolist()[0] == 0.004
    assert trees["volume_increment_m3_yr"].isna().tolist() == [False, True, True, True]


def test_load_nbi7_trees(tmp_path):
    path = tmp_path / "NBI7_boomgegevens.csv"
    path.write_text(
        "plot_number,tree_number,tree_species,**tree_class,distance,stems_per_ha,"
        "diameter_mm,harvest_status,**volume_increment_m3\n"
        "12,1,FS,4,55,79.6,300,,0.01\n"  # class 4 = suppressed, alive in NBI7
        "12,2,FS,5,60,0,250,2,\n"  # standing dead, outside the circle
    )
    trees = load_nbi7_trees(path)
    assert list(trees.columns) == [*TREE_COLUMNS, "harvest_status"]
    assert trees["is_living"].tolist() == [True, False]
    assert str(trees["harvest_status"].dtype) == "Int64"
    assert trees["harvest_status"].isna().tolist() == [True, False]
    assert trees["volume_increment_m3_yr"].isna().tolist() == [False, True]


def test_load_plots(tmp_path):
    nbi6 = tmp_path / "NBI6_plotmetingen.csv"
    nbi6.write_bytes(
        "plotnummer,opnamedatum,oppervlakte_totaal_dm2,straal,"
        "Bijgroei_volume_m3_ha_jaar,opmerking\n"
        "12,07/15/13 10:30:00,125663.7,20,8.5,één\n"
        "13,,31415.9,10,,niet bezocht\n".encode("latin-1"))  # Latin-1 like the NBI6 export
    nbi7 = tmp_path / "NBI7_plotmetingen.csv"
    nbi7.write_text(
        "plot_number,survey_datetime,area_dm2,radius_m,volume_growth_m3_ha_yr\n"
        "12,07/15/2019 10:30:00,62831.9,20,9.1\n")
    p6, p7 = load_nbi6_plots(nbi6), load_nbi7_plots(nbi7)
    cols = ["survey", "plot_id", "year", "plot_area_ha", "radius_m", "volume_growth_m3_ha_yr"]
    assert list(p6.columns) == list(p7.columns) == cols
    assert p6["year"].tolist()[0] == 2013 and p6["year"].isna().tolist() == [False, True]
    assert p6["plot_area_ha"].round(6).tolist() == [0.125664, 0.031416]  # dm² → ha
    assert p7["year"].tolist() == [2019]


def test_load_stand_forms(tmp_path):
    nbi6 = tmp_path / "NBI6_plotmetingen.csv"
    nbi6.write_bytes("plotnummer,verschijningsvorm,opmerking\n12.0,1a.1.1,één\n13,95,\n"
                     .encode("latin-1"))  # Latin-1 like the NBI6 export
    nbi7 = tmp_path / "NBI7_plotmetingen.csv"
    nbi7.write_text("plot_number,stand_form\n12,92\n")
    forms = load_stand_forms(nbi6, nbi7)
    assert forms.values.tolist() == [["NBI6", "12", "1a.1.1"], ["NBI6", "13", "95"],
                                     ["NBI7", "12", "92"]]


def test_load_permanent_plots(tmp_path):
    path = tmp_path / "NBI6_NBI7_permanent.csv"
    path.write_text("ID,plotnummer,levendvolumenbi6\n1,7220,181.7\n2,10476.0,95.0\n")
    assert load_permanent_plots(path) == {"7220", "10476"}


def test_load_replacement_plots(tmp_path):
    path = tmp_path / "NBI7_plotmetingen.csv"
    path.write_text(
        "plot_number,plot_number_old,radius_m\n"
        "91001,65071.0,20\n"
        "91002,,20\n"  # not a replacement plot
        "90001,65070.0,20\n"  # renumbered before NBI6, not a replacement plot
        "91004,62457.0,10\n")
    replaced_by = load_replacement_plots(path)
    assert replaced_by.to_dict() == {"65071": "91001", "62457": "91004"}


def test_several_replacement_plots_are_refused(tmp_path):
    path = tmp_path / "NBI7_plotmetingen.csv"
    path.write_text("plot_number,plot_number_old\n91001,65071.0\n91003,65071.0\n")
    with pytest.raises(ValueError, match="several replacement plots"):
        load_replacement_plots(path)


def test_nbi6_rows_of_replaced_plots_take_the_replacement_id():
    replaced_by = pd.Series({"65071": "91001"})
    df = pd.DataFrame({"survey": ["NBI6", "NBI6", "NBI7", "NBI7"],
                       "plot_id": ["65071", "7220", "65071", "91001"]})
    out = use_replacement_ids(df, replaced_by)
    assert out["plot_id"].tolist() == ["91001", "7220", "65071", "91001"]  # NBI7 ids unchanged
    assert df["plot_id"].tolist()[0] == "65071"  # the input is not changed


def test_replacement_id_already_in_nbi6_is_refused():
    df = pd.DataFrame({"survey": ["NBI6", "NBI6"], "plot_id": ["65071", "91001"]})
    with pytest.raises(ValueError, match="already in NBI6"):
        use_replacement_ids(df, pd.Series({"65071": "91001"}))


def test_plots_surveyed_in_nbi7():
    forms = pd.DataFrame({
        "survey": ["NBI6"] + ["NBI7"] * 7,
        "plot_id": ["1", "2", "3", "4", "5", "6", "7", "8"],
        "stand_form": ["1a.1.1", "1a.1.1", "91", "95", "92", "93", "94", "96"],
    })
    # 1 is absent from NBI7; 92–94 and 96 were not surveyed; 91 and 95 were.
    assert plots_surveyed_in_nbi7(forms) == {"2", "3", "4"}


# ---- loaders: the sample of the real exports ----------------------------------------
def test_loaders_read_the_sample_exports(nbi_sample):
    t6 = load_nbi6_trees(nbi_sample / "NBI6_boomgegevens.csv")
    t7 = load_nbi7_trees(nbi_sample / "NBI7_boomgegevens.csv")
    p7 = load_nbi7_plots(nbi_sample / "NBI7_plotmetingen.csv")
    # NBI6 class 4 (dead) is never living; NBI7 class 4 (suppressed) is, with DBH ≥ 5 cm.
    assert not t6.loc[t6["tree_class"] == 4, "is_living"].any()
    assert t7.loc[(t7["tree_class"] == 4) & (t7["diameter_mm"] >= 50), "is_living"].all()
    for ids in (t6["plot_id"], t7["plot_id"], p7["plot_id"]):
        assert ids.str.fullmatch(r"\d+").all()
    assert pd.api.types.is_integer_dtype(p7["year"])
