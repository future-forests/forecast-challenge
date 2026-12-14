#############################################################################
######  Missing data of the forecast table: plot status per survey,    ######
######  non-missing values per column, numbers for the README          ######
#############################################################################
#
# Explains why plots, rows and values are missing from nbi_forecast.csv.
# Script: missing_data_report.py; outputs and their README: ../missing_data/.
#

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from forecast.figures import SURVEY_COLORS, _style_axes
from nbi.inventory import (
    REPLACEMENT_MIN_ID,
    STAND_FORMS_NOT_MEASURED,
    SURVEYS,
    TABLE_COLUMNS,
    plot_id_sort_key,
)

# ---- plot status -------------------------------------------------------------
IN_TABLE = "in table"
IN_TABLE_NO_LIVING = "in table, no living tree (harvest or mortality only)"
DROPPED = "living trees, dropped: not surveyed in NBI7"
NOT_IN_SURVEY = "plot not in survey"
NO_TREE_RECORDS = "forest, no tree records"
NO_LIVING_TREE = "trees, none living >=5 cm in circle"
# Stand forms 91–96: first the points not measured (92–94), then the points
# that were not forest (91, 95, 96).
STAND_FORM_ORDER = ("92", "93", "94", "91", "95", "96")
STATUS_ORDER = (
    IN_TABLE,
    IN_TABLE_NO_LIVING,
    DROPPED,
    NOT_IN_SURVEY,
    *(f"{code} {STAND_FORMS_NOT_MEASURED[code]}" for code in STAND_FORM_ORDER),
    NO_TREE_RECORDS,
    NO_LIVING_TREE,
)


def plot_status(table, stand_forms, trees):
    """
    One row per plot id of the NBI6 and NBI7 plot tables (stand_forms), with
    the status of the plot in each survey. Plot ids, in stand_forms, trees and
    table alike, are those of the table (NBI6 ids of replaced plots → NBI7
    replacement id). The first matching status wins:

    in table                       ≥ 1 row with living stems
    in table, no living tree       only 0-stem rows (all its trees were harvested or died)
    plot not in survey             the id is absent from that survey's plot table
    living trees, dropped          living trees ≥ 5 cm in the circle, but the plot is
                                   not in the table (NBI7 did not survey it)
    91–96 <stand form>             not measured, or not forest
    forest, no tree records        no tallied tree at all
    trees, none living ≥ 5 cm      only dead, lying, removed or out-of-circle trees
    """
    ids = sorted(set(stand_forms["plot_id"]), key=plot_id_sort_key)
    out = pd.DataFrame({"plot_id": ids})
    for survey in SURVEYS:
        rows = table[table["survey"] == survey]
        in_table = set(rows["plot_id"])
        with_stems = set(rows.loc[rows["n_stems_ha"] > 0, "plot_id"])
        forms = (stand_forms[stand_forms["survey"] == survey]
                 .set_index("plot_id")["stand_form"].to_dict())
        survey_trees = trees[trees["survey"] == survey]
        tallied = set(survey_trees["plot_id"])
        living = set(survey_trees.loc[survey_trees["is_living"]
                                      & (survey_trees["stems_per_ha"].fillna(0) > 0), "plot_id"])

        def status(plot_id):
            if plot_id in with_stems:
                return IN_TABLE
            if plot_id in in_table:
                return IN_TABLE_NO_LIVING
            if plot_id not in forms:
                return NOT_IN_SURVEY
            if plot_id in living:  # whatever its stand form (even 95 deforested)
                return DROPPED
            code = forms[plot_id]
            if code in STAND_FORMS_NOT_MEASURED:
                return f"{code} {STAND_FORMS_NOT_MEASURED[code]}"
            if plot_id not in tallied:
                return NO_TREE_RECORDS
            return NO_LIVING_TREE

        out[survey] = out["plot_id"].map(status)
    return out


def status_counts(status):
    """Plots per status (rows, in STATUS_ORDER) and survey (columns), without unseen statuses."""
    counts = pd.DataFrame({s: status[s].value_counts() for s in SURVEYS})
    counts = counts.reindex(STATUS_ORDER).fillna(0).astype(int)
    return counts[counts.sum(axis=1) > 0]


# ---- figures -----------------------------------------------------------------
def _grouped_barh(ax, labels, values_by_survey, legend_labels):
    """Horizontal bars, one group per label (top to bottom), one bar per survey."""
    height = 0.38
    for i, survey in enumerate(SURVEYS):
        values = values_by_survey[survey]
        y = [k + (i - 0.5) * height for k in range(len(labels))]
        bars = ax.barh(y, values, height=height * 0.95, color=SURVEY_COLORS[survey],
                       label=legend_labels[survey])
        ax.bar_label(bars, labels=[f"{v:,}" for v in values], padding=3,
                     fontsize=8, color="#52514e")
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels)
    ax.invert_yaxis()  # first label on top
    _style_axes(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color="#e6e5e0", linewidth=0.6)
    ax.tick_params(axis="y", labelsize=9)
    ax.legend(fontsize=9, frameon=False, loc="lower right")


def plot_status_figure(status, path):
    """Bar chart of status_counts: plots per status and survey."""
    counts = status_counts(status)
    fig, ax = plt.subplots(figsize=(10, 0.5 * len(counts) + 1.2))
    _grouped_barh(ax, list(counts.index), {s: counts[s].tolist() for s in SURVEYS},
                  {s: s for s in SURVEYS})
    ax.set_xlim(0, counts.to_numpy().max() * 1.1)
    ax.set_xlabel("plots", fontsize=9, color="#52514e")
    ax.set_title(f"Plot status per survey ({len(status):,} plot ids in NBI6 ∪ NBI7)",
                 fontsize=11, loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def non_missing_figure(table, path):
    """Bar chart: non-missing values of each column of the table, per survey."""
    columns = [c for c in TABLE_COLUMNS if c != "survey"]
    rows = {s: table[table["survey"] == s] for s in SURVEYS}
    values = {s: [int(rows[s][c].notna().sum()) for c in columns] for s in SURVEYS}
    fig, ax = plt.subplots(figsize=(10, 0.48 * len(columns) + 1.2))
    _grouped_barh(ax, columns, values, {s: f"{s} ({len(rows[s]):,} rows)" for s in SURVEYS})
    ax.set_xlim(0, max(len(r) for r in rows.values()) * 1.1)
    ax.set_xlabel("non-missing values (rows)", fontsize=9, color="#52514e")
    ax.set_title("Non-missing values per column, nbi_forecast.csv", fontsize=11, loc="left")
    fig.text(0.01, 0.01, "Dynamics (dbh_growth_*, recruitment, harvest, mortality) are NA by "
             "design on NBI6 rows and on non-permanent plots.", fontsize=8, color="#52514e")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=120)
    plt.close(fig)


def write_missing_data(table, status, out_dir):
    """plot_status.csv and the two figures in out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    status.to_csv(out_dir / "plot_status.csv", index=False)
    plot_status_figure(status, out_dir / "plot_status_per_survey.png")
    non_missing_figure(table, out_dir / "non_missing_per_column.png")


# ---- numbers quoted in ../missing_data/README.md -------------------------------
def summary_lines(table, status, plots, trees, permanent):
    """The numbers of missing_data/README.md, section by section, as text lines."""
    lines = [f"plot ids in NBI6 ∪ NBI7 plot tables: {len(status):,}", "",
             "§1 plots per status:", status_counts(status).to_string()]

    # survey date missing: status of those plots
    for survey in SURVEYS:
        no_date = plots[(plots["survey"] == survey) & plots["year"].isna()]["plot_id"]
        why = status.loc[status["plot_id"].isin(no_date), survey].value_counts().to_dict()
        lines.append(f"{survey} plots without survey date: {len(no_date):,} {why}")
    # plots of NBI6: kept without NBI7 rows, dropped, replaced
    only6 = (status["NBI6"] == IN_TABLE) & ~status["NBI7"].isin([IN_TABLE, IN_TABLE_NO_LIVING])
    dropped = status["NBI6"] == DROPPED
    for label, rows in (("NBI6 rows only (kept)", only6), ("dropped", dropped)):
        lines.append(f"{label}: {rows.sum():,} plots; NBI7 status "
                     f"{status.loc[rows, 'NBI7'].value_counts().to_dict()}")
    in_table = {s: set(table.loc[table["survey"] == s, "plot_id"]) for s in SURVEYS}
    replaced = {p for p in in_table["NBI6"] if plot_id_sort_key(p) >= REPLACEMENT_MIN_ID}
    lines.append(f"replacement plots (id ≥ {REPLACEMENT_MIN_ID}) with NBI6 rows: {len(replaced):,} "
                 f"({len(replaced & in_table['NBI7']):,} with NBI7 rows)")

    # §3 rows
    both = len(permanent & in_table["NBI6"] & in_table["NBI7"])
    dyn = table[(table["survey"] == "NBI7") & table["permanent"]]
    zero = dyn[dyn["n_stems_ha"] == 0]
    no_rec = dyn[dyn["recruitment_stems_ha"].isna()]
    lines += [
        "", f"§3 permanent plots: {len(permanent):,}; in the table for both surveys: {both:,}",
        f"NBI7 rows on permanent plots: {len(dyn):,}",
        f"  without dbh_growth (no survivor): {dyn['dbh_growth_mean_cm'].isna().sum():,}",
        f"  0-stem rows: {len(zero):,} on {zero['plot_id'].nunique():,} plots "
        f"({len(set(zero['plot_id']) - set(dyn.loc[dyn['n_stems_ha'] > 0, 'plot_id'])):,} plots "
        "with only 0-stem rows)",
        f"  without recruitment: {len(no_rec):,} on {no_rec['plot_id'].nunique():,} plots; "
        f"NBI7 forest area 0: {(no_rec['plot_area_ha'] == 0).sum():,} rows",
    ]

    # §4 values
    lines += ["", "§4 missing values on rows that exist:"]
    for col in ("plot_area_ha", "volume_growth_m3_ha_yr"):
        for survey in SURVEYS:
            miss = table[(table["survey"] == survey) & table[col].isna()]
            if len(miss):
                plot_ids = ", ".join(sorted(miss["plot_id"].unique(), key=plot_id_sort_key))
                lines.append(f"{col}, {survey}: {len(miss):,} rows (plots {plot_ids})")

    # §5 trees
    lines += ["", "§5 tree records:"]
    for survey in SURVEYS:
        t = trees[trees["survey"] == survey]
        classes = {int(k): int(v) for k, v in t["tree_class"].value_counts().sort_index().items()}
        outside = (t["is_living"] & (t["stems_per_ha"].fillna(0) == 0)).sum()
        lines.append(f"{survey}: {len(t):,} records; per tree class {classes}; "
                     f"living ≥ 5 cm outside the circle: {outside:,}")
    return lines
