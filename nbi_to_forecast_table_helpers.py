#############################################################################
######  Helper functions: NBI6 + NBI7 trees and plots → forecast       ######
######  challenge table (plot × survey × species, long format)         ######
#############################################################################

import math
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ---- paths ------------------------------------------------------------------
DEFAULT_NBI6_TREES = "data/NBI6_boomgegevens.csv"  # Access data_NBI6_boomgegevens
DEFAULT_NBI6_PLOTS = "data/NBI6_plotmetingen.csv"
DEFAULT_NBI7_TREES = "data/NBI7_boomgegevens.csv"
DEFAULT_NBI7_PLOTS = "data/NBI7_plotmetingen.csv"
DEFAULT_PERMANENT = "data/NBI6_NBI7_permanent.csv"  # data_permanent_NBI6_NBI7

SURVEYS = ("NBI6", "NBI7")

# ---- units and plot-size standardisation ------------------------------------
DM2_PER_HA = 1_000_000.0
M2_PER_HA = 10_000.0
# One common patch for every plot: the largest NBI circle (20 m radius).
# Each tallied tree becomes round(stems_per_ha × REFERENCE_AREA_HA) copies.
REFERENCE_RADIUS_M = 20.0
REFERENCE_AREA_HA = math.pi * REFERENCE_RADIUS_M**2 / M2_PER_HA  # 0.1257 ha
MIN_DBH_MM = 50.0  # NBI tally threshold (5 cm)

# ---- tree classes (lookup_Boomklasse) ----------------------------------------
# Class 4 is "dead" in NBI6 but "suppressed" (alive) in NBI7.
LIVING_CLASSES = {"NBI6": frozenset({1, 2, 3}), "NBI7": frozenset({1, 2, 3, 4})}

# ---- NBI7 tree fate (Access table lookup_Oogststatus) ------------------------
# Harvest: 1 felled, 11 felled for deforestation. Mortality: 2 dead, 3 and 8
# windthrow (8: fallen outside the plot), 9 lying stem < 5 cm (rotten).
HARVEST_STATUS_CODES = frozenset({1, 11})
MORTALITY_STATUS_CODES = frozenset({2, 3, 8, 9})
# NBI7 tree classes counted as mortality when the tree was living in NBI6:
# 5 = standing dead. Lying (7, 8) and broken stem (6) are not counted.
MORTALITY_TREE_CLASSES_NBI7 = frozenset({5})

SURVEY_DATE_FORMATS = ("%m/%d/%y %H:%M:%S", "%m/%d/%Y %H:%M:%S")

TABLE_COLUMNS = [
    "plot_id",
    "survey",
    "year",
    "permanent",
    "species_code",
    "plot_area_ha",
    # state (both surveys)
    "n_stems_patch",
    "dbh_min_cm",
    "dbh_mean_cm",
    "dbh_max_cm",
    "basal_area_m2_ha",
    "volume_growth_m3_ha_yr",
    # dynamics NBI6 → NBI7 (NBI7 rows on permanent plots; NA otherwise)
    "dbh_growth_min_cm",
    "dbh_growth_mean_cm",
    "dbh_growth_max_cm",
    "recruitment_stems_ha",
    "harvest_stems_patch",
    "mortality_stems_patch",
]
DYNAMIC_COLUMNS = [
    "dbh_growth_min_cm",
    "dbh_growth_mean_cm",
    "dbh_growth_max_cm",
    "recruitment_stems_ha",
    "harvest_stems_patch",
    "mortality_stems_patch",
]


# ---- parsing -----------------------------------------------------------------
def parse_survey_date(value):
    """Parse Access survey datetime string to datetime, or None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    for fmt in SURVEY_DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _normalize_code(value):
    """Normalize float-like codes (1.0) to integer strings (1); NA → ""."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return ""
    try:
        return str(int(float(text)))
    except ValueError:
        return text


def _to_int(series):
    return pd.to_numeric(series, errors="coerce").astype("Int64")


# ---- loaders (one common schema per table, both surveys) --------------------
def _copies_on_patch(df):
    """
    Integer copies of each tree on the 0.1257 ha reference patch.

    exact = stems_per_ha × REFERENCE_AREA_HA (stems_per_ha = 10,000 / plot
    area in m²; 0 for trees outside the circle). For living trees, exact
    values are rounded by largest remainder within each plot × species, so
    Σ copies = round(Σ exact) and plot totals stay unbiased whatever the
    radius. Other trees: per-tree round().
    """
    exact = df["stems_per_ha"].fillna(0) * REFERENCE_AREA_HA
    copies = np.round(exact)  # default for non-living trees
    pool = df["is_living"] & (exact > 0)
    e = exact[pool]
    floor = np.floor(e)
    frac = e - floor
    keys = [df.loc[pool, "plot_id"], df.loc[pool, "species_code"]]
    # Largest remainder: every tree gets floor(exact); the n_up trees of the
    # group with the largest fractional parts get one extra copy, so that
    # the group total equals round(Σ exact).
    n_up = (np.round(e.groupby(keys).transform("sum"))
            - floor.groupby(keys).transform("sum"))
    tmp = pd.DataFrame({"frac": frac, "p": keys[0], "s": keys[1]})
    # rank 0 = largest remainder in its group; stable sort keeps ties in file order
    rank = (tmp.sort_values("frac", ascending=False, kind="stable")
            .groupby(["p", "s"]).cumcount().reindex(tmp.index))
    copies[pool] = floor + (rank < n_up)
    return copies.astype(int)


def _standardise_trees(df, survey):
    """Common tree schema + living flag + copies on the reference patch."""
    df["survey"] = survey
    df["plot_id"] = df["plot_id"].map(_normalize_code)
    df["tree_number"] = df["tree_number"].map(_normalize_code)
    for col in ("diameter_mm", "distance_dm", "stems_per_ha"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["tree_class"] = _to_int(df["tree_class"])
    df["distance_m"] = df["distance_dm"] / 10.0  # distance to plot centre
    # Missing class or DBH → not living (fillna(False)).
    df["is_living"] = (
        df["tree_class"].isin(LIVING_CLASSES[survey]).fillna(False).astype(bool)
        & (df["diameter_mm"] >= MIN_DBH_MM).fillna(False).astype(bool)
    )
    df["n_copies"] = _copies_on_patch(df)
    keep =["survey", "plot_id", "tree_number", "species_code", "diameter_mm",
            "tree_class", "distance_m", "stems_per_ha", "is_living", "n_copies"]
    if "harvest_status" in df.columns:
        df["harvest_status"] = _to_int(df["harvest_status"])
        keep.append("harvest_status")
    return df[keep]


def load_nbi6_trees(path=DEFAULT_NBI6_TREES):
    """NBI6 trees (Access export data_NBI6_boomgegevens, Dutch headers)."""
    df = pd.read_csv(path, dtype={"plotnummer": str, "boomnummer": str})
    df = df.rename(columns={
        "plotnummer": "plot_id",
        "boomnummer": "tree_number",
        "boomsoort": "species_code",
        "boomklasse": "tree_class",
        "afstand": "distance_dm",
        "NstamHA": "stems_per_ha",  # per-tree expansion factor, 0 outside the circle
    })
    return _standardise_trees(df, "NBI6")


def load_nbi7_trees(path=DEFAULT_NBI7_TREES):
    """NBI7 trees (English headers)."""
    df = pd.read_csv(path, dtype={"plot_number": str, "tree_number": str})
    df = df.rename(columns={
        "plot_number": "plot_id",
        "tree_species": "species_code",
        "**tree_class": "tree_class",  # header as spelled in the NBI7 export
        "distance": "distance_dm",
    })
    return _standardise_trees(df, "NBI7")


def _standardise_plots(df, survey):
    df["survey"] = survey
    df["plot_id"] = df["plot_id"].map(_normalize_code)
    dates = df["survey_date"].map(parse_survey_date)
    df["year"] = pd.array([d.year if d else pd.NA for d in dates], dtype="Int64")
    for col in ("area_dm2", "radius_m", "volume_growth_m3_ha_yr"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["plot_area_ha"] = df["area_dm2"] / DM2_PER_HA
    return df[["survey", "plot_id", "year", "plot_area_ha", "radius_m",
               "volume_growth_m3_ha_yr"]]


def load_nbi6_plots(path=DEFAULT_NBI6_PLOTS):
    """NBI6 plotmetingen (Dutch headers, Latin-1)."""
    df = pd.read_csv(path, dtype={"plotnummer": str}, encoding="latin-1")
    df = df.rename(columns={
        "plotnummer": "plot_id",
        "opnamedatum": "survey_date",
        "oppervlakte_totaal_dm2": "area_dm2",
        "straal": "radius_m",
        "Bijgroei_volume_m3_ha_jaar": "volume_growth_m3_ha_yr",
    })
    return _standardise_plots(df, "NBI6")


def load_nbi7_plots(path=DEFAULT_NBI7_PLOTS):
    """NBI7 plotmetingen (English headers)."""
    df = pd.read_csv(path, dtype={"plot_number": str})
    df = df.rename(columns={"plot_number": "plot_id",
                            "survey_datetime": "survey_date"})
    return _standardise_plots(df, "NBI7")


def load_permanent_plots(path=DEFAULT_PERMANENT):
    """Plot ids remeasured at the same location in NBI6 and NBI7."""
    df = pd.read_csv(path, dtype={"plotnummer": str}, usecols=["plotnummer"])
    return set(df["plotnummer"].map(_normalize_code))


# ---- state variables (both surveys) -----------------------------------------
def aggregate_species_state(trees):
    """
    Living trees inside the circle, on the 0.1257 ha reference patch.

    One row per (survey, plot_id, species_code) with ≥ 1 copy. DBH mean and
    basal area are over the virtual (copied) trees.
    """
    live = trees[trees["is_living"] & (trees["n_copies"] > 0)].copy()
    live["dbh_cm"] = live["diameter_mm"] / 10.0
    live["ba_m2"] = math.pi * (live["dbh_cm"] / 200.0) ** 2  # π r², r [m] = DBH [cm] / 200
    # Copy-weighted sums; min / max are over tallied trees (copies don't change them).
    live["w_dbh"] = live["n_copies"] * live["dbh_cm"]
    live["w_ba"] = live["n_copies"] * live["ba_m2"]
    out = (
        live.groupby(["survey", "plot_id", "species_code"])
        .agg(
            n_stems_patch=("n_copies", "sum"),
            dbh_min_cm=("dbh_cm", "min"),
            dbh_max_cm=("dbh_cm", "max"),
            w_dbh=("w_dbh", "sum"),
            w_ba=("w_ba", "sum"),
        )
        .reset_index()
    )
    out["dbh_mean_cm"] = out["w_dbh"] / out["n_stems_patch"]
    out["basal_area_m2_ha"] = out["w_ba"] / REFERENCE_AREA_HA
    return out.drop(columns=["w_dbh", "w_ba"])


# ---- dynamics NBI6 → NBI7 (permanent plots only) ----------------------------
def aggregate_dbh_growth(nbi6, nbi7, permanent):
    """Survivors (living in both, inside the NBI7 circle): DBH_NBI7 − DBH_NBI6."""
    t7 = nbi7[nbi7["is_living"] & (nbi7["n_copies"] > 0)
              & nbi7["plot_id"].isin(permanent)]
    t6 = nbi6[nbi6["is_living"]][["plot_id", "tree_number", "diameter_mm"]]
    # Inner join on (plot, tree number) = survivors: trees are re-identified
    # by their number on permanent plots.
    m = t7.merge(t6, on=["plot_id", "tree_number"], suffixes=("", "_nbi6"))
    m["g"] = (m["diameter_mm"] - m["diameter_mm_nbi6"]) / 10.0
    m["w_g"] = m["n_copies"] * m["g"]  # mean weighted by NBI7 copies
    out = (
        m.groupby(["plot_id", "species_code"])
        .agg(dbh_growth_min_cm=("g", "min"), dbh_growth_max_cm=("g", "max"),
             w_g=("w_g", "sum"), w=("n_copies", "sum"))
        .reset_index()
    )
    out["dbh_growth_mean_cm"] = out["w_g"] / out["w"]
    return out.drop(columns=["w_g", "w"])


def aggregate_recruitment(nbi6, nbi7, plots, permanent):
    """
    New living NBI7 trees (tree_number absent from NBI6) inside the smaller of
    the two circles, in stems/ha over the NBI6 → NBI7 interval:

        n_new(dist ≤ min(r6, r7)) / (π min(r6, r7)² × forest share NBI7)

    Forest share = NBI7 plot area / nominal NBI7 circle (edge plots < 1).
    Ingrowth is not back-modelled. 0 for species present without recruits;
    NA where a radius is missing.
    """
    r = plots.pivot(index="plot_id", columns="survey", values="radius_m")
    a7 = plots[plots["survey"] == "NBI7"].set_index("plot_id")["plot_area_ha"]
    geo = pd.DataFrame({"r6": r.get("NBI6"), "r7": r.get("NBI7")})
    # Plots without both radii drop out here → area NaN → recruitment NA.
    geo = geo[(geo["r6"] > 0) & (geo["r7"] > 0)]
    geo["r_min"] = geo[["r6", "r7"]].min(axis=1)
    circle7_ha = math.pi * geo["r7"] ** 2 / M2_PER_HA
    # clip: rounding of area_dm2 puts full circles just above 1 (max 1.00002)
    geo["share"] = (a7.reindex(geo.index) / circle7_ha).clip(upper=1.0)
    geo["area_ha"] = math.pi * geo["r_min"] ** 2 / M2_PER_HA * geo["share"]

    live7 = nbi7[nbi7["is_living"] & nbi7["plot_id"].isin(permanent)].copy()
    # All NBI6 tree numbers, any class or DBH: a tree already tallied in NBI6
    # (even dead or < 5 cm) is not a recruit.
    old = set(zip(nbi6["plot_id"], nbi6["tree_number"]))
    live7["is_new"] = [k not in old for k in zip(live7["plot_id"], live7["tree_number"])]
    live7 = live7.join(geo[["r_min"]], on="plot_id")
    live7["is_recruit"] = live7["is_new"] & (live7["distance_m"] <= live7["r_min"])
    # Raw tree counts, not copies: the area is the actual sampled area.
    out = (
        live7.groupby(["plot_id", "species_code"])["is_recruit"].sum()
        .rename("n_recruits").reset_index()
        .join(geo[["area_ha"]], on="plot_id")
    )
    out["recruitment_stems_ha"] = out["n_recruits"] / out["area_ha"].where(out["area_ha"] > 0)
    return out[["plot_id", "species_code", "recruitment_stems_ha"]]


def aggregate_harvest_mortality(nbi6, nbi7, permanent):
    """
    Plot level: NBI6-living trees harvested or dead by NBI7, as copies on the
    reference patch using the NBI6 weight. 0 on permanent plots without such
    trees.

    harvest   = fate code in HARVEST_STATUS_CODES (removed)
    mortality = fate code in MORTALITY_STATUS_CODES (dead, removed)
                or NBI7 class in MORTALITY_TREE_CLASSES_NBI7 (standing dead)
    """
    # All NBI7 records, not only living ones: harvested and dead trees are
    # kept in NBI7 with their fate code / class.
    t7 = nbi7[["plot_id", "tree_number", "harvest_status", "tree_class"]]
    # NBI6 weight: a removed tree has no meaningful NBI7 expansion factor.
    t6 = nbi6[nbi6["is_living"]][["plot_id", "tree_number", "n_copies"]]
    m = t7.merge(t6, on=["plot_id", "tree_number"])
    harvested = m["harvest_status"].isin(HARVEST_STATUS_CODES).fillna(False).astype(bool)
    dead = (
        m["harvest_status"].isin(MORTALITY_STATUS_CODES).fillna(False).astype(bool)
        | m["tree_class"].isin(MORTALITY_TREE_CLASSES_NBI7).fillna(False).astype(bool)
    )
    if (harvested & dead).any():
        raise ValueError("A tree is counted as both harvested and dead")
    m["h"] = m["n_copies"] * harvested
    m["d"] = m["n_copies"] * dead
    sums = m.groupby("plot_id")[["h", "d"]].sum()
    # Index on all permanent plots so plots without events get 0, not NA.
    out = pd.DataFrame(index=sorted(permanent))
    out.index.name = "plot_id"
    out["harvest_stems_patch"] = sums["h"].reindex(out.index).fillna(0).astype(int)
    out["mortality_stems_patch"] = sums["d"].reindex(out.index).fillna(0).astype(int)
    return out.reset_index()


# ---- table --------------------------------------------------------------------
def build_forecast_table(nbi6_trees, nbi7_trees, plots, permanent):
    """Long table: one row per (plot_id, survey, species_code) present."""
    trees = pd.concat([nbi6_trees, nbi7_trees], ignore_index=True)
    table = aggregate_species_state(trees)
    table = table.merge(
        plots[["survey", "plot_id", "year", "plot_area_ha", "volume_growth_m3_ha_yr"]],
        on=["survey", "plot_id"], how="left",
    )
    table["permanent"] = table["plot_id"].isin(permanent)

    # Outer: a species can have recruits but no survivors, or the reverse.
    # Left merge onto the state table: dynamics only land on existing rows.
    dyn = (
        aggregate_dbh_growth(nbi6_trees, nbi7_trees, permanent)
        .merge(aggregate_recruitment(nbi6_trees, nbi7_trees, plots, permanent),
               on=["plot_id", "species_code"], how="outer")
        .assign(survey="NBI7")
    )
    table = table.merge(dyn, on=["survey", "plot_id", "species_code"], how="left")
    # Harvest / mortality are plot level: repeated on every species row.
    hm = aggregate_harvest_mortality(nbi6_trees, nbi7_trees, permanent).assign(survey="NBI7")
    table = table.merge(hm, on=["survey", "plot_id"], how="left")
    # Dynamics only for NBI7 rows on permanent plots; NBI6 rows are NA (never 0).
    has_dynamics = (table["survey"] == "NBI7") & table["permanent"]
    table.loc[~has_dynamics, DYNAMIC_COLUMNS] = np.nan
    for col in ("harvest_stems_patch", "mortality_stems_patch", "year"):
        table[col] = table[col].astype("Int64")  # nullable int: keeps NA
    table["plot_sort"] = table["plot_id"].astype(int)  # plot_id is a string; sort numerically
    table = table.sort_values(["plot_sort", "survey", "species_code"])
    return table[TABLE_COLUMNS].reset_index(drop=True)


# ---- checks -------------------------------------------------------------------
COORDINATE_COLUMNS = frozenset(
    {"lat", "lon", "lng", "latitude", "longitude", "x", "y", "x_rd", "y_rd",
     "easting", "northing", "inspire grid", "inspire_grid", "grid", "geometry"}
)


def assert_no_coordinates(df):
    """Refuse to write any table with a location column."""
    bad = [c for c in df.columns if str(c).strip().lower() in COORDINATE_COLUMNS]
    if bad:
        raise ValueError(f"Coordinate columns must not be written: {bad}")


def assert_dynamics_na_for_nbi6(table):
    nbi6 = table[table["survey"] == "NBI6"]
    filled = [c for c in DYNAMIC_COLUMNS if nbi6[c].notna().any()]
    if filled:
        raise ValueError(f"NBI6 rows must have NA dynamics: {filled}")


# Distribution figures: (stem, title, ((label, column, grain), ...)).
# grain "plot" = one row per (survey, plot_id); else all species rows.
DISTRIBUTION_GROUPS = (
    ("year", "Survey year", (("Year", "year", "plot"),)),
    ("plot_area", "Plot area (ha)", (("Plot area", "plot_area_ha", "plot"),)),
    ("n_stems", "Stems on the 0.1257 ha patch (species)",
     (("Stems", "n_stems_patch", "species"),)),
    ("dbh", "DBH (cm, species)",
     (("DBH min", "dbh_min_cm", "species"), ("DBH mean", "dbh_mean_cm", "species"),
      ("DBH max", "dbh_max_cm", "species"))),
    ("basal_area", "Basal area (m²/ha, species)",
     (("Basal area", "basal_area_m2_ha", "species"),)),
    ("volume_growth", "Volume growth (m³/ha/yr, plot)",
     (("Volume growth", "volume_growth_m3_ha_yr", "plot"),)),
    ("dbh_growth", "DBH growth NBI6→NBI7 (cm, species)",
     (("DBH growth min", "dbh_growth_min_cm", "species"),
      ("DBH growth mean", "dbh_growth_mean_cm", "species"),
      ("DBH growth max", "dbh_growth_max_cm", "species"))),
    ("recruitment", "Recruitment NBI6→NBI7 (stems/ha, species)",
     (("Recruitment", "recruitment_stems_ha", "species"),)),
    ("harvest_mortality", "Harvest / mortality NBI6→NBI7 (stems on patch, plot)",
     (("Harvest", "harvest_stems_patch", "plot"),
      ("Mortality", "mortality_stems_patch", "plot"))),
)
SURVEY_COLORS = {"NBI6": "#2a78d6", "NBI7": "#eb6834"}  # categorical slots 1, 2


def _style_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color("#b5b4ae")
    ax.spines["bottom"].set_color("#b5b4ae")
    ax.tick_params(colors="#52514e", labelsize=8)
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.6)
    ax.set_axisbelow(True)


def _distribution_panel(ax, out, col, grain, title):
    data = out.drop_duplicates(["survey", "plot_id"]) if grain == "plot" else out
    series = {
        s: pd.to_numeric(data.loc[data["survey"] == s, col], errors="coerce")
        .astype(float).dropna()
        for s in SURVEYS
    }
    series = {s: v for s, v in series.items() if not v.empty}
    _style_axes(ax)
    ax.set_title(title, fontsize=9, color="#0b0b0b", loc="left")
    ax.set_ylabel("count", fontsize=8, color="#52514e")
    if not series:
        return
    if col == "year":
        for s, v in series.items():
            c = v.astype(int).value_counts().sort_index()
            ax.bar(c.index, c.values, color=SURVEY_COLORS[s], width=0.8, label=s)
        ax.set_xticks(sorted({y for v in series.values() for y in v.astype(int)}))
        ax.tick_params(axis="x", rotation=45)
    else:
        allv = pd.concat(series.values())
        # Shared bins over the 0.1–99.9 % range; outliers clipped into the end bins.
        lo, hi = allv.quantile(0.001), allv.quantile(0.999)
        bins = np.linspace(lo, hi if hi > lo else lo + 1, 41)
        for s, v in series.items():
            ax.hist(v.clip(lo, hi), bins=bins, histtype="step", linewidth=1.5,
                    color=SURVEY_COLORS[s], label=f"{s} (n={len(v):,})")
    ax.set_xlabel(col, fontsize=8, color="#52514e")
    ax.legend(fontsize=7, frameon=False)


def plot_numeric_distributions(out, figures_dir):
    """Grouped distribution PNGs (NBI6 vs NBI7) under figures_dir."""
    figures_dir = Path(figures_dir)
    figures_dir.mkdir(parents=True, exist_ok=True)
    for stem, fig_title, panels in DISTRIBUTION_GROUPS:
        n = len(panels)
        ncols = min(n, 3)
        fig, axes = plt.subplots(1, ncols, figsize=(4.5 * ncols, 3.4), squeeze=False)
        for ax, (label, col, grain) in zip(axes[0], panels):
            _distribution_panel(ax, out, col, grain, fig_title if n == 1 else label)
        if n > 1:
            fig.suptitle(fig_title, fontsize=10, x=0.01, ha="left")
        fig.tight_layout()
        fig.savefig(figures_dir / f"dist_{stem}.png", dpi=120)
        plt.close(fig)


def check_forecast_table(out, figures_dir="output/checks"):
    """Data checks: invariants + distribution plots."""
    assert_no_coordinates(out)
    assert_dynamics_na_for_nbi6(out)
    plot_numeric_distributions(out, figures_dir)
