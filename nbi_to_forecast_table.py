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
#
# Variables
# ---------
# Identifiers
#   plot_id                NBI plot number (same id in NBI6 and NBI7)
#   survey                 NBI6 (2012–2013) or NBI7 (2017–2021)
#   year                   calendar year of the survey date
#   permanent              plot remeasured at the same location (trees re-identified)
#   species_code           NBI species code (lookup_NBI7_Boomsoort)
#   plot_area_ha           forested plot area, area_dm2 / 1e6
#
# State, both surveys (living trees: NBI6 class 1–3, NBI7 class 1–4; DBH ≥ 5 cm)
#   n_stems_patch          stems on the 0.1257 ha patch, Σ copies
#   dbh_min/mean/max_cm    DBH; mean over copies
#   basal_area_m2_ha       Σ copies × basal area / 0.1257
#   volume_growth_m3_ha_yr official plot increment (plotmetingen, both surveys)
#
# Dynamics NBI6 → NBI7 (NBI7 rows on permanent plots only; NA otherwise and
# always NA on NBI6 rows)
#   dbh_growth_*_cm        survivors: (DBH_NBI7 − DBH_NBI6) / 10; min/mean/max
#   recruitment_stems_ha   new tree numbers inside the smaller of the two
#                          circles / (smaller circle × forest share), over the interval
#   harvest_stems_patch    NBI6-living trees with harvest_status in {1, 11},
#                          copies from the NBI6 weight
#   mortality_stems_patch  NBI6-living trees with harvest_status in {2, 3, 8, 9}
#                          or NBI7 tree class 5 (standing dead)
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

from nbi_to_forecast_table_helpers import (
    DEFAULT_NBI6_PLOTS,
    DEFAULT_NBI6_TREES,
    DEFAULT_NBI7_PLOTS,
    DEFAULT_NBI7_TREES,
    DEFAULT_PERMANENT,
    assert_no_coordinates,
    build_forecast_table,
    check_forecast_table,
    load_nbi6_plots,
    load_nbi6_trees,
    load_nbi7_plots,
    load_nbi7_trees,
    load_permanent_plots,
)

DEFAULT_OUTPUT = "output/nbi_forecast.csv"
DEFAULT_CHECKS_DIR = "output/checks"


# %% Set-up paths
output_path = DEFAULT_OUTPUT
checks_dir = DEFAULT_CHECKS_DIR

# Optional: python nbi_to_forecast_table.py [output.csv]
# Ignore flags (e.g. Jupyter --f=kernel.json) so notebook mode keeps defaults.
_cli_args = [a for a in sys.argv[1:] if not a.startswith("-")]
if len(_cli_args) >= 1:
    output_path = _cli_args[0]


# %% (In Jupyter debug, don't run this cell)
def main():
    # %% Open data
    nbi6_trees = load_nbi6_trees(DEFAULT_NBI6_TREES)
    nbi7_trees = load_nbi7_trees(DEFAULT_NBI7_TREES)
    plots = pd.concat(
        [load_nbi6_plots(DEFAULT_NBI6_PLOTS), load_nbi7_plots(DEFAULT_NBI7_PLOTS)],
        ignore_index=True,
    )
    permanent = load_permanent_plots(DEFAULT_PERMANENT)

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
