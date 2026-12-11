###############################################################################
######  Convert NBI6 + NBI7 trees and plots to a forecast challenge      ######
######  table (long: one row per plot × survey × species)                ######
###############################################################################
#
# Plot-size standardisation
# -------------------------
# NBI plots are circles of 5–20 m radius (chosen so ≥ ~20 trees ≥ 5 cm fall
# inside), cut to the forested part at stand edges. Every tallied tree is
# turned into round(stems_per_ha × 0.1257 ha) identical copies, so every
# plot sits on the same 0.1257 ha reference patch (the 20 m circle).
# stems_per_ha = 10,000 / plot area (m²) (NBI7 stems_per_ha, NBI6 NstamHA);
# trees outside the current circle have stems_per_ha = 0 → 0 copies.
# Stem numbers and basal area are the patch sums ÷ 0.1257 ha (per ha).
#
# Variables: definitions and units of every column are in zenodo/README.md;
# methods and NA rules in README.md, section "Inventory table".
#
# No plot coordinates are read or written (see assert_no_coordinates).
#

# %% Libraries and functions
# Uncomment next two lines for interactive debugging (notebook mode):
# %load_ext autoreload
# %autoreload 2
import os
import sys

import pandas as pd

from forecast.checks import check_forecast_table
from forecast.table import add_patch_copies, build_forecast_table
from nbi.inventory import (
    load_nbi6_plots,
    load_nbi6_trees,
    load_nbi7_plots,
    load_nbi7_trees,
    load_permanent_plots,
)
from common.paths import (
    CHECKS_DIR,
    FORECAST_TABLE,
    NBI6_PLOTS,
    NBI6_TREES,
    NBI7_PLOTS,
    NBI7_TREES,
    PERMANENT_PLOTS,
)
from nbi.plot_locations import assert_no_coordinates

# %% Set-up paths
output_path = FORECAST_TABLE
checks_dir = CHECKS_DIR

# Optional: python nbi_to_forecast_table.py [output.csv]
# Ignore flags (e.g. Jupyter --f=kernel.json) so notebook mode keeps defaults.
_cli_args = [a for a in sys.argv[1:] if not a.startswith("-")]
if len(_cli_args) >= 1:
    output_path = _cli_args[0]


# %% (In Jupyter debug, don't run this cell)
def main():
    # %% Open data
    nbi6_trees = load_nbi6_trees(NBI6_TREES)
    nbi7_trees = load_nbi7_trees(NBI7_TREES)
    plots = pd.concat(
        [load_nbi6_plots(NBI6_PLOTS), load_nbi7_plots(NBI7_PLOTS)],
        ignore_index=True,
    )
    permanent = load_permanent_plots(PERMANENT_PLOTS)

    # %% Plot-size standardisation: copies of each tree on the reference patch
    nbi6_trees = add_patch_copies(nbi6_trees)
    nbi7_trees = add_patch_copies(nbi7_trees)

    # %% Build table
    out = build_forecast_table(nbi6_trees, nbi7_trees, plots, permanent)

    # %% Check data
    check_forecast_table(out, figures_dir=checks_dir)

    # %% Write output
    assert_no_coordinates(out)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    out.to_csv(output_path, index=False)
    print(f"Wrote {output_path} ({len(out):,} rows)")


# %%
if __name__ == "__main__":
    main()
