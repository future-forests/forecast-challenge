#############################################################################
######  Forecast table methods: copies on the 0.1257 ha reference      ######
######  patch, state and dynamics per plot × species, table assembly   ######
#############################################################################
#
# Works on the common tree / plot schema returned by the loaders in
# nbi/inventory.py. Column definitions: zenodo/README.md; methods: README.md,
# "Inventory table".
#

import math

import numpy as np
import pandas as pd

from nbi.inventory import (
    DYNAMIC_COLUMNS,
    HARVEST_STATUS_CODES,
    M2_PER_HA,
    MORTALITY_STATUS_CODES,
    MORTALITY_TREE_CLASSES_NBI7,
    REFERENCE_AREA_HA,
    TABLE_COLUMNS,
    plot_id_sort_key,
)


# ---- plot-size standardisation ------------------------------------------------
def copies_on_patch(df):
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


def add_patch_copies(trees):
    """
    Trees of one survey (common schema) + n_copies, the copies of each tree
    on the reference patch (copies_on_patch). Call once per survey: the
    rounding groups are plot × species within a survey.
    """
    return trees.assign(n_copies=copies_on_patch(trees))


# ---- state variables (both surveys) -----------------------------------------
def aggregate_species_state(trees):
    """
    Living trees inside the circle, on the 0.1257 ha reference patch.

    One row per (survey, plot_id, species_code) with ≥ 1 copy. Stems, DBH
    mean and basal area are over the virtual (copied) trees; stems and basal
    area are per ha (÷ REFERENCE_AREA_HA). Volume growth uses the NBI
    expansion factor, as the official plot value does, so the species values
    of a plot add up to that value.
    """
    live = trees[trees["is_living"] & (trees["n_copies"] > 0)].copy()
    live["dbh_cm"] = live["diameter_mm"] / 10.0
    live["ba_m2"] = math.pi * (live["dbh_cm"] / 200.0) ** 2  # π r², r [m] = DBH [cm] / 200
    # Copy-weighted sums; min / max are over tallied trees (copies don't change them).
    live["w_dbh"] = live["n_copies"] * live["dbh_cm"]
    live["w_ba"] = live["n_copies"] * live["ba_m2"]
    # m³/yr per tree × trees/ha; a tree without increment adds 0, as in the official value
    live["w_vol"] = live["stems_per_ha"] * live["volume_increment_m3_yr"]
    out = (
        live.groupby(["survey", "plot_id", "species_code"])
        .agg(
            n_copies=("n_copies", "sum"),
            dbh_min_cm=("dbh_cm", "min"),
            dbh_max_cm=("dbh_cm", "max"),
            w_dbh=("w_dbh", "sum"),
            w_ba=("w_ba", "sum"),
            volume_growth_m3_ha_yr=("w_vol", "sum"),
        )
        .reset_index()
    )
    out["n_stems_ha"] = out["n_copies"] / REFERENCE_AREA_HA
    out["dbh_mean_cm"] = out["w_dbh"] / out["n_copies"]
    out["basal_area_m2_ha"] = out["w_ba"] / REFERENCE_AREA_HA
    return out.drop(columns=["n_copies", "w_dbh", "w_ba"])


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


def aggregate_recruitment(nbi6, nbi7, plots, rows):
    """
    New living NBI7 trees (tree_number absent from NBI6) inside the smaller of
    the two circles, in stems/ha over the NBI6 → NBI7 interval, for each
    plot × species of rows (the NBI7 rows of permanent plots):

        n_new(dist ≤ min(r6, r7)) / (π min(r6, r7)² × forest share NBI7)

    Forest share = NBI7 plot area / nominal NBI7 circle (edge plots < 1).
    Ingrowth is not back-modelled. 0 for a species without recruits; NA
    where a radius is missing or the NBI7 forest area is 0.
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

    live7 = nbi7[nbi7["is_living"] & nbi7["plot_id"].isin(set(rows["plot_id"]))].copy()
    # All NBI6 tree numbers, any class or DBH: a tree already tallied in NBI6
    # (even dead or < 5 cm) is not a recruit.
    old = set(zip(nbi6["plot_id"], nbi6["tree_number"]))
    live7["is_new"] = [k not in old for k in zip(live7["plot_id"], live7["tree_number"])]
    live7 = live7.join(geo[["r_min"]], on="plot_id")
    live7["is_recruit"] = live7["is_new"] & (live7["distance_m"] <= live7["r_min"])
    # Raw tree counts, not copies: the area is the actual sampled area.
    n_recruits = live7.groupby(["plot_id", "species_code"])["is_recruit"].sum()
    out = rows[["plot_id", "species_code"]].reset_index(drop=True)
    keys = pd.MultiIndex.from_frame(out)
    out["n_recruits"] = n_recruits.reindex(keys).fillna(0).to_numpy()
    out = out.join(geo[["area_ha"]], on="plot_id")
    out["recruitment_stems_ha"] = out["n_recruits"] / out["area_ha"].where(out["area_ha"] > 0)
    return out[["plot_id", "species_code", "recruitment_stems_ha"]]


def aggregate_harvest_mortality(nbi6, nbi7, permanent):
    """
    NBI6-living trees of permanent plots harvested or dead by NBI7, per plot ×
    species, in stems per ha: copies on the reference patch using the NBI6
    weight, ÷ REFERENCE_AREA_HA. One row per plot × species with at least one
    such copy (the other NBI7 rows of permanent plots get 0 in
    build_forecast_table).

    harvest   = fate code in HARVEST_STATUS_CODES (removed)
    mortality = fate code in MORTALITY_STATUS_CODES (dead, removed)
                or NBI7 class in MORTALITY_TREE_CLASSES_NBI7 (standing dead)
    """
    # All NBI7 records, not only living ones: harvested and dead trees are
    # kept in NBI7 with their fate code / class.
    t7 = nbi7[["plot_id", "tree_number", "harvest_status", "tree_class"]]
    # NBI6 weight and species: the tree as it was when living, so that per
    # species NBI6 stems − harvest − mortality + recruits ≈ NBI7 stems.
    t6 = nbi6[nbi6["is_living"] & nbi6["plot_id"].isin(permanent)][
        ["plot_id", "tree_number", "species_code", "n_copies"]]
    m = t7.merge(t6, on=["plot_id", "tree_number"])
    harvested = m["harvest_status"].isin(HARVEST_STATUS_CODES).fillna(False).astype(bool)
    dead = (
        m["harvest_status"].isin(MORTALITY_STATUS_CODES).fillna(False).astype(bool)
        | m["tree_class"].isin(MORTALITY_TREE_CLASSES_NBI7).fillna(False).astype(bool)
    )
    if (harvested & dead).any():
        raise ValueError("A tree is counted as both harvested and dead")
    m["harvest_stems_ha"] = m["n_copies"] * harvested
    m["mortality_stems_ha"] = m["n_copies"] * dead
    out = m.groupby(["plot_id", "species_code"])[
        ["harvest_stems_ha", "mortality_stems_ha"]].sum()
    out = out[(out > 0).any(axis=1)] / REFERENCE_AREA_HA  # copies → stems per ha
    return out.reset_index()


def removed_species_rows(state, removals):
    """
    NBI7 rows for the species that lost trees to harvest or mortality but
    have no living tree left on the plot at NBI7 (e.g. a clear-cut plot):
    0 stems, 0 basal area, 0 volume growth, DBH NA. Without these rows the
    removals of such a species would have no row to go on.
    """
    living7 = state.loc[state["survey"] == "NBI7", ["plot_id", "species_code"]]
    keys = removals[["plot_id", "species_code"]].merge(living7, how="left", indicator=True)
    gone = keys.loc[keys["_merge"] == "left_only", ["plot_id", "species_code"]]
    return gone.assign(survey="NBI7", n_stems_ha=0.0, basal_area_m2_ha=0.0,
                       volume_growth_m3_ha_yr=0.0)


# ---- table --------------------------------------------------------------------
def build_forecast_table(nbi6_trees, nbi7_trees, plots, permanent):
    """
    Long table: one row per (plot_id, survey, species_code) with living trees,
    plus on permanent plots one NBI7 row with 0 stems per species whose trees
    were all harvested or died (removed_species_rows). Trees must carry
    n_copies (add_patch_copies).
    """
    trees = pd.concat([nbi6_trees, nbi7_trees], ignore_index=True)
    state = aggregate_species_state(trees)
    removals = aggregate_harvest_mortality(nbi6_trees, nbi7_trees, permanent)
    table = pd.concat([state, removed_species_rows(state, removals)], ignore_index=True)
    plot_vars = plots[["survey", "plot_id", "year", "plot_area_ha", "volume_growth_m3_ha_yr"]]
    table = table.merge(
        plot_vars.rename(columns={"volume_growth_m3_ha_yr": "plot_volume_growth"}),
        on=["survey", "plot_id"], how="left",
    )
    # Species volume growth adds up to the official plot value: NA where that is NA.
    table.loc[table["plot_volume_growth"].isna(), "volume_growth_m3_ha_yr"] = np.nan
    table["permanent"] = table["plot_id"].isin(permanent)
    has_dynamics = (table["survey"] == "NBI7") & table["permanent"]

    # Outer: a species can have recruits but no survivors, or the reverse.
    # Left merge onto the table: dynamics only land on existing rows.
    dyn = (
        aggregate_dbh_growth(nbi6_trees, nbi7_trees, permanent)
        .merge(aggregate_recruitment(nbi6_trees, nbi7_trees, plots,
                                     table.loc[has_dynamics]),
               on=["plot_id", "species_code"], how="outer")
        .merge(removals, on=["plot_id", "species_code"], how="outer")
        .assign(survey="NBI7")
    )
    table = table.merge(dyn, on=["survey", "plot_id", "species_code"], how="left")
    # Dynamics only for NBI7 rows on permanent plots; NBI6 rows are NA (never 0).
    has_dynamics = (table["survey"] == "NBI7") & table["permanent"]
    events = ["harvest_stems_ha", "mortality_stems_ha"]
    table.loc[has_dynamics, events] = table.loc[has_dynamics, events].fillna(0)
    table.loc[~has_dynamics, DYNAMIC_COLUMNS] = np.nan
    table["year"] = table["year"].astype("Int64")  # nullable int: keeps NA
    table["plot_sort"] = table["plot_id"].map(plot_id_sort_key)  # plot_id is a string
    table = table.sort_values(["plot_sort", "survey", "species_code"])
    return table[TABLE_COLUMNS].reset_index(drop=True)


def keep_plots(table, plot_ids):
    """Rows of the plots in plot_ids. Refuses to drop a plot with NBI7 rows (a plot to forecast)."""
    lost = set(table.loc[table["survey"] == "NBI7", "plot_id"]) - set(plot_ids)
    if lost:
        raise ValueError(f"{len(lost)} plots with NBI7 rows would be dropped, "
                         f"e.g. {min(lost, key=plot_id_sort_key)}")
    return table[table["plot_id"].isin(plot_ids)].reset_index(drop=True)
