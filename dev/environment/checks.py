#############################################################################
######  Checks of the environment table: structure and value ranges    ######
#############################################################################

import warnings

from environment.sources import SOIL_COLUMNS, SOIL_DEPTHS, soil_column


def check_environment_table(table, plot_ids):
    """Structural and range checks; prints non-missing counts per column."""
    assert table["plot_id"].is_unique, "one row per plot expected"
    assert set(table["plot_id"]) == set(plot_ids), "plot ids differ from forecast table"
    ph_cols = [soil_column("phh2o", d) for d in SOIL_DEPTHS]
    texture_cols = [c for c in SOIL_COLUMNS if c not in ph_cols]
    ranges = {"slope_deg": (0, 90),
              **{c: (2, 11) for c in ph_cols}, **{c: (0, 100) for c in texture_cols}}
    for col, (lo, hi) in ranges.items():
        v = table[col].dropna()
        n_bad = int(((v < lo) | (v > hi)).sum())
        if n_bad:
            warnings.warn(f"{col}: {n_bad} values outside [{lo}, {hi}]")
    for depth in SOIL_DEPTHS:
        cols = [soil_column(p, depth) for p in ("clay", "silt", "sand")]
        total = table[cols].sum(axis=1, min_count=3).dropna()
        n_off = int(((total - 100).abs() > 2).sum())
        if n_off:
            warnings.warn(f"{depth}: clay + silt + sand ≠ 100 ± 2 % for {n_off} plots")
    print("Non-missing values per column:")
    print(table.notna().sum().to_string())
