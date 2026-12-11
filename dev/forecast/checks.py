#############################################################################
######  Checks of the forecast table: invariants + distribution        ######
######  figures                                                        ######
#############################################################################

from forecast.figures import plot_numeric_distributions
from nbi.inventory import DYNAMIC_COLUMNS
from common.paths import CHECKS_DIR
from nbi.plot_locations import assert_no_coordinates


def assert_dynamics_na_for_nbi6(table):
    nbi6 = table[table["survey"] == "NBI6"]
    filled = [c for c in DYNAMIC_COLUMNS if nbi6[c].notna().any()]
    if filled:
        raise ValueError(f"NBI6 rows must have NA dynamics: {filled}")


def assert_zero_stem_rows_hold_removals(table):
    """A row without living stems only holds harvest or mortality (NBI7, permanent plot)."""
    zero = table[table["n_stems_patch"] == 0]
    removed = zero["harvest_stems_patch"].fillna(0) + zero["mortality_stems_patch"].fillna(0)
    bad = zero[(zero["survey"] != "NBI7") | zero["permanent"].ne(True) | (removed <= 0)]
    if len(bad):
        raise ValueError(f"{len(bad)} rows with 0 stems but no harvest or mortality, "
                         f"e.g. plot {bad['plot_id'].iloc[0]} {bad['survey'].iloc[0]}")


def check_forecast_table(out, figures_dir=CHECKS_DIR):
    """Data checks: invariants + distribution plots."""
    assert_no_coordinates(out)
    assert_dynamics_na_for_nbi6(out)
    assert_zero_stem_rows_hold_removals(out)
    plot_numeric_distributions(out, figures_dir)
