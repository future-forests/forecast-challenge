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


def check_forecast_table(out, figures_dir=CHECKS_DIR):
    """Data checks: invariants + distribution plots."""
    assert_no_coordinates(out)
    assert_dynamics_na_for_nbi6(out)
    plot_numeric_distributions(out, figures_dir)
