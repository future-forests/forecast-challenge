"""Plot status and missing-data figures (forecast/missing.py)."""
import numpy as np
import pandas as pd

from forecast.missing import (
    DROPPED,
    IN_TABLE,
    IN_TABLE_NO_LIVING,
    NO_LIVING_TREE,
    NO_TREE_RECORDS,
    NOT_IN_SURVEY,
    plot_status,
    status_counts,
    summary_lines,
    write_missing_data,
)
from nbi.inventory import TABLE_COLUMNS


def inputs():
    """
    Six plot ids, one per status in NBI7 (all of them in the table for NBI6):
    1 in table; 2 only 0-stem rows; 3 absent from the NBI7 plot table;
    4 stand form 95; 5 forest without tree records; 6 trees, none living.
    """
    ids = ["1", "2", "3", "4", "5", "6"]
    table = pd.DataFrame({c: np.nan for c in TABLE_COLUMNS}, index=range(8))
    table["plot_id"] = ids + ["1", "2"]
    table["survey"] = ["NBI6"] * 6 + ["NBI7"] * 2
    table["species_code"] = "FS"
    table["permanent"] = True
    table["year"] = [2013] * 6 + [2019] * 2
    table["n_stems_ha"] = [5] * 6 + [4, 0]
    table.loc[7, "harvest_stems_ha"] = 5
    stand_forms = pd.DataFrame({
        "survey": ["NBI6"] * 6 + ["NBI7"] * 5,
        "plot_id": ids + ["1", "2", "4", "5", "6"],
        "stand_form": ["1a.1.1"] * 6 + ["1a.1.1", "1a.1.1", "95", "1a.1.1", "1a.1.1"],
    })
    trees = pd.DataFrame({
        "survey": ["NBI6"] * 6 + ["NBI7"] * 3,
        "plot_id": ids + ["1", "2", "6"],
        "tree_class": [1] * 6 + [1, 0, 7],
        "is_living": [True] * 6 + [True, False, False],
        "stems_per_ha": [7.96] * 6 + [7.96, np.nan, 7.96],
    })
    plots = pd.DataFrame({"survey": stand_forms["survey"], "plot_id": stand_forms["plot_id"],
                          "year": pd.array([2013] * 6 + [2019, 2019, pd.NA, 2019, 2019],
                                           dtype="Int64")})
    return table, stand_forms, trees, plots


def test_dropped_plot_with_living_trees():
    """A plot with living NBI6 trees but no rows was dropped, whatever its NBI6 stand form."""
    table, stand_forms, trees, _ = inputs()
    table = table[table["plot_id"] != "3"]  # 3 is absent from NBI7
    stand_forms.loc[(stand_forms["survey"] == "NBI6") & (stand_forms["plot_id"] == "3"),
                    "stand_form"] = "95"
    status = plot_status(table, stand_forms, trees).set_index("plot_id")
    assert status.loc["3"].tolist() == [DROPPED, NOT_IN_SURVEY]
    assert (status.drop("3")["NBI6"] == IN_TABLE).all()


def test_plot_status_per_survey():
    table, stand_forms, trees, _ = inputs()
    status = plot_status(table, stand_forms, trees)
    assert status["plot_id"].tolist() == ["1", "2", "3", "4", "5", "6"]
    assert (status["NBI6"] == IN_TABLE).all()
    assert status["NBI7"].tolist() == [IN_TABLE, IN_TABLE_NO_LIVING, NOT_IN_SURVEY,
                                       "95 deforested", NO_TREE_RECORDS, NO_LIVING_TREE]
    counts = status_counts(status)
    assert counts.loc[IN_TABLE].tolist() == [6, 1]
    assert counts.sum().tolist() == [6, 6]


def test_missing_data_files_and_summary(tmp_path):
    table, stand_forms, trees, plots = inputs()
    status = plot_status(table, stand_forms, trees)
    write_missing_data(table, status, tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == {
        "plot_status.csv", "plot_status_per_survey.png", "non_missing_per_column.png"}
    assert pd.read_csv(tmp_path / "plot_status.csv", dtype=str).equals(status)
    text = "\n".join(summary_lines(table, status, plots, trees, permanent={"1", "2"}))
    assert "0-stem rows: 1 on 1 plots (1 plots with only 0-stem rows)" in text
    assert "NBI7 plots without survey date: 1 {'95 deforested': 1}" in text
