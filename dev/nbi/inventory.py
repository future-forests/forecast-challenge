#############################################################################
######  NBI6 + NBI7: constants, column definitions, plot ids and       ######
######  loaders (raw NBI exports → one common schema per table)        ######
#############################################################################
#
# Everything specific to the Dutch NBI lives here: survey names, tree-class
# and fate codes, header renames, date formats and plot-id parsing. The
# generic methods (forecast/table.py) work on the common schema the loaders
# return. Column definitions and units: zenodo/README.md; methods and NA
# rules: README.md, "Inventory table".
#

import math
from datetime import datetime

import pandas as pd

from common.paths import NBI6_PLOTS, NBI6_TREES, NBI7_PLOTS, NBI7_TREES, PERMANENT_PLOTS

SURVEYS = ("NBI6", "NBI7")

# ---- units and plot-size standardisation ------------------------------------
DM2_PER_HA = 1_000_000.0
M2_PER_HA = 10_000.0
# One common patch for every plot: the largest NBI circle (20 m radius).
# Each tallied tree becomes round(stems_per_ha × REFERENCE_AREA_HA) copies;
# stem counts in the table are copies / REFERENCE_AREA_HA (stems per ha).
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

# ---- stand form (lookup_NBI7_Verschijningsvorm) -------------------------------
# Codes 91–96: the point was not measured as forest; the NBI7 database sets
# all measurement fields of these plots to N/A (NBI7 README, July 2024).
STAND_FORMS_NOT_MEASURED = {
    "91": "not forest",
    "92": "no permission",
    "93": "inaccessible",
    "94": "not visited",
    "95": "deforested",
    "96": "not in selection",
}
# NBI7 points that were not surveyed (92–94 not measured, 96 not in the
# sample): their NBI7 state is unknown. Their NBI6 rows are dropped from the
# forecast table (plots_surveyed_in_nbi7).
STAND_FORMS_NOT_SURVEYED_NBI7 = frozenset({"92", "93", "94", "96"})

# NBI7 replacement plots have ids from 91000 on. Lower ids with a
# plot_number_old (90xxx) were renumbered before NBI6 and are not replacements.
REPLACEMENT_MIN_ID = 91000

SURVEY_DATE_FORMATS = ("%m/%d/%y %H:%M:%S", "%m/%d/%Y %H:%M:%S")

# ---- columns of the forecast table (definitions: zenodo/README.md) -----------
# dynamics NBI6 → NBI7 (NBI7 rows on permanent plots; NA otherwise)
DYNAMIC_COLUMNS = [
    "dbh_growth_min_cm",
    "dbh_growth_mean_cm",
    "dbh_growth_max_cm",
    "recruitment_stems_ha",
    "harvest_stems_ha",
    "mortality_stems_ha",
]
TABLE_COLUMNS = [
    "plot_id",
    "survey",
    "year",
    "permanent",
    "species_code",
    "plot_area_ha",
    # state (both surveys)
    "n_stems_ha",
    "dbh_min_cm",
    "dbh_mean_cm",
    "dbh_max_cm",
    "basal_area_m2_ha",
    "volume_growth_m3_ha_yr",
    *DYNAMIC_COLUMNS,
]


# ---- plot and tree ids -------------------------------------------------------
def normalize_id(value):
    """
    NBI plot or tree number → canonical string. Float-like codes ("1234.0",
    1234.0) become integer strings ("1234"); NA or empty → "". Other text is
    kept, stripped. Used for every id read from any source (NBI CSVs,
    plot_number_old, coordinates workbook) so that ids always match.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return ""
    try:
        return str(int(float(text)))
    except ValueError:
        return text


def plot_id_sort_key(plot_id):
    """Plot ids are strings; sort them by their number."""
    return int(plot_id)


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


def _to_int(series):
    return pd.to_numeric(series, errors="coerce").astype("Int64")


# ---- loaders (one common schema per table, both surveys) --------------------
def _standardise_trees(df, survey):
    """
    Common tree schema + living flag. Copies on the reference patch are added
    afterwards by forecast_table.add_patch_copies.
    """
    df["survey"] = survey
    df["plot_id"] = df["plot_id"].map(normalize_id)
    df["tree_number"] = df["tree_number"].map(normalize_id)
    for col in ("diameter_mm", "distance_dm", "stems_per_ha", "volume_increment_m3_yr"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["tree_class"] = _to_int(df["tree_class"])
    df["distance_m"] = df["distance_dm"] / 10.0  # distance to plot centre
    # Missing class or DBH → not living (fillna(False)).
    df["is_living"] = (
        df["tree_class"].isin(LIVING_CLASSES[survey]).fillna(False).astype(bool)
        & (df["diameter_mm"] >= MIN_DBH_MM).fillna(False).astype(bool)
    )
    keep = ["survey", "plot_id", "tree_number", "species_code", "diameter_mm",
            "tree_class", "distance_m", "stems_per_ha", "volume_increment_m3_yr",
            "is_living"]
    if "harvest_status" in df.columns:
        df["harvest_status"] = _to_int(df["harvest_status"])
        keep.append("harvest_status")
    return df[keep]


def load_nbi6_trees(path=NBI6_TREES):
    """NBI6 trees (Access export data_NBI6_boomgegevens, Dutch headers)."""
    df = pd.read_csv(path, dtype={"plotnummer": str, "boomnummer": str})
    df = df.rename(columns={
        "plotnummer": "plot_id",
        "boomnummer": "tree_number",
        "boomsoort": "species_code",
        "boomklasse": "tree_class",
        "afstand": "distance_dm",
        "NstamHA": "stems_per_ha",  # per-tree expansion factor, 0 outside the circle
        # per-tree annual volume increment (m³/yr), living trees only;
        # Σ increment × stems_per_ha = official plot volume growth (m³/ha/yr)
        "Bijgroei_Volume_m3": "volume_increment_m3_yr",
    })
    return _standardise_trees(df, "NBI6")


def load_nbi7_trees(path=NBI7_TREES):
    """NBI7 trees (English headers)."""
    df = pd.read_csv(path, dtype={"plot_number": str, "tree_number": str})
    df = df.rename(columns={
        "plot_number": "plot_id",
        "tree_species": "species_code",
        "**tree_class": "tree_class",  # header as spelled in the NBI7 export
        "distance": "distance_dm",
        "**volume_increment_m3": "volume_increment_m3_yr",  # as NBI6 Bijgroei_Volume_m3
    })
    return _standardise_trees(df, "NBI7")


def _standardise_plots(df, survey):
    df["survey"] = survey
    df["plot_id"] = df["plot_id"].map(normalize_id)
    dates = df["survey_date"].map(parse_survey_date)
    df["year"] = pd.array([d.year if d else pd.NA for d in dates], dtype="Int64")
    for col in ("area_dm2", "radius_m", "volume_growth_m3_ha_yr"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["plot_area_ha"] = df["area_dm2"] / DM2_PER_HA
    return df[["survey", "plot_id", "year", "plot_area_ha", "radius_m",
               "volume_growth_m3_ha_yr"]]


def load_nbi6_plots(path=NBI6_PLOTS):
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


def load_nbi7_plots(path=NBI7_PLOTS):
    """NBI7 plotmetingen (English headers)."""
    df = pd.read_csv(path, dtype={"plot_number": str})
    df = df.rename(columns={"plot_number": "plot_id",
                            "survey_datetime": "survey_date"})
    return _standardise_plots(df, "NBI7")


def load_stand_forms(nbi6_path=NBI6_PLOTS, nbi7_path=NBI7_PLOTS):
    """Stand form of every plot of both plot tables: survey, plot_id, stand_form (text code)."""
    nbi6 = pd.read_csv(nbi6_path, usecols=["plotnummer", "verschijningsvorm"], dtype=str,
                       encoding="latin-1")
    nbi7 = pd.read_csv(nbi7_path, usecols=["plot_number", "stand_form"], dtype=str)
    frames = [
        nbi6.set_axis(["plot_id", "stand_form"], axis=1).assign(survey="NBI6"),
        nbi7.set_axis(["plot_id", "stand_form"], axis=1).assign(survey="NBI7"),
    ]
    df = pd.concat(frames, ignore_index=True)
    df["plot_id"] = df["plot_id"].map(normalize_id)
    df["stand_form"] = df["stand_form"].str.strip()
    return df[["survey", "plot_id", "stand_form"]]


def load_permanent_plots(path=PERMANENT_PLOTS):
    """Plot ids remeasured at the same location in NBI6 and NBI7."""
    df = pd.read_csv(path, dtype={"plotnummer": str}, usecols=["plotnummer"])
    return set(df["plotnummer"].map(normalize_id))


def load_replacement_plots(path=NBI7_PLOTS):
    """
    NBI7 replacement plots: Series old plot id → id of the NBI7 plot
    (≥ REPLACEMENT_MIN_ID) whose plot_number_old is that id. NBI7 crews set up
    a replacement plot at the same location when an earlier point could not be
    found (NBI7 field instruction, WOt-technical report 151).
    """
    nbi7 = pd.read_csv(path, usecols=["plot_number", "plot_number_old"],
                       dtype=str).dropna()
    nbi7["plot_number"] = nbi7["plot_number"].map(normalize_id)
    nbi7["plot_number_old"] = nbi7["plot_number_old"].map(normalize_id)  # "65071.0" → "65071"
    nbi7 = nbi7[nbi7["plot_number"].map(plot_id_sort_key) >= REPLACEMENT_MIN_ID]
    several = nbi7["plot_number_old"].duplicated(keep=False)
    if several.any():
        raise ValueError("Old plot ids with several replacement plots: "
                         f"{sorted(set(nbi7.loc[several, 'plot_number_old']))}")
    return nbi7.set_index("plot_number_old")["plot_number"].rename_axis("plot_id")


def use_replacement_ids(df, replaced_by):
    """
    NBI6 rows (trees, plots or stand forms) of a plot that NBI7 replaced take
    the id of the replacement plot, which lies at the same location: plot ids
    are NBI7 ids. Trees cannot be re-identified across the two ids, so such a
    plot is not permanent. Rows of other surveys are left as they are.
    """
    nbi6 = df["survey"] == "NBI6"
    clash = set(replaced_by.to_numpy()) & set(df.loc[nbi6, "plot_id"])
    if clash:
        raise ValueError(f"Replacement plot ids already in NBI6: {sorted(clash)}")
    df = df.copy()
    df.loc[nbi6, "plot_id"] = df.loc[nbi6, "plot_id"].map(lambda p: replaced_by.get(p, p))
    return df


def plots_surveyed_in_nbi7(stand_forms):
    """
    Plot ids of the NBI7 plot table whose stand form is not in
    STAND_FORMS_NOT_SURVEYED_NBI7: plots whose NBI7 state is known, even when
    it is not forest or holds no living tree.
    """
    nbi7 = stand_forms[stand_forms["survey"] == "NBI7"]
    return set(nbi7.loc[~nbi7["stand_form"].isin(STAND_FORMS_NOT_SURVEYED_NBI7), "plot_id"])
