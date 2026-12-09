###############################################################################
######  Convert daily AgERA5 v2.0 and monthly ERA5-Land climate to a     ######
######  monthly climate forcing table (one row per plot × year × month)  ######
###############################################################################
#
# Inputs (download_climate.py, gitignored; see README):
#   data/environment/climate/agera5/<name>_<year>_<months>.zip      daily, one NetCDF per day
#   data/environment/climate/era5_land_monthly/era5land_monthly_<sp|strd>.nc  monthly means
#
# Variables: definitions and units of every column are in zenodo/README.md;
# methods and NA rules in README.md, section "Climate table".
#
# Monthly values are computed from unrounded daily values and rounded to
# 2 decimals. Plots in the same 0.1° cell have identical values.
#
# Exact plot coordinates are read only to find the 1 km cell and never
# written (assert_no_coordinates).
#

# %% Libraries and functions
# Uncomment next two lines for interactive debugging (notebook mode):
# %load_ext autoreload
# %autoreload 2
import os
import sys

from climate.checks import check_climate_table
from climate.table import build_climate_table, build_daily_cells
from common.paths import CLIMATE_DIR, CLIMATE_TABLE
from nbi.plot_locations import assert_no_coordinates, load_plot_ids, load_plot_locations

# %% Set-up paths
output_path = CLIMATE_TABLE
climate_dir = CLIMATE_DIR

# Optional: python climate_to_forcing_table.py [output.csv] [climate_dir]
# Ignore flags (e.g. Jupyter --f=kernel.json) so notebook mode keeps defaults.
_cli_args = [a for a in sys.argv[1:] if not a.startswith("-")]
if len(_cli_args) >= 1:
    output_path = _cli_args[0]
if len(_cli_args) >= 2:
    climate_dir = _cli_args[1]


# %% (In Jupyter debug, don't run this cell)
def main():
    # %% Open data
    plot_ids = load_plot_ids()
    locations = load_plot_locations(plot_ids)
    days, daily, land, plot_cell = build_daily_cells(locations, climate_dir)

    # %% Build table
    out = build_climate_table(days, daily, land, plot_cell)

    # %% Check data
    check_climate_table(out, locations)

    # %% Write output
    assert_no_coordinates(out)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    out.to_csv(output_path, index=False)
    print(f"Wrote {output_path} ({len(out):,} rows, {out.shape[1]} columns)")


# %%
if __name__ == "__main__":
    main()
