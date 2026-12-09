###############################################################################
######  Convert terrain (ASTER GDEM v3) and soil (SoilGrids 2.0) rasters ######
######  to a static environmental forcing table (one row per plot)       ######
###############################################################################
#
# Inputs (download_environment.py, gitignored; see README):
#   data/environment/aster_gdem_v3/ASTGTMV003_<tile>_dem.tif
#   data/environment/soilgrids/<prop>/<prop>_<depth>_mean.tif   clay silt sand phh2o
#   data/environment/soilgrids/wrb/MostProbable.tif (+ .rat.json legend)
#
# Variables: definitions and units of every column are in zenodo/README.md;
# methods and NA rules in README.md, section "Environmental table".
#
# All forcings are aggregated to the INSPIRE 1 km × 1 km cell of the plot;
# plots in the same cell have identical values.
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

from environment.checks import check_environment_table
from environment.table import build_environment_table
from common.paths import ENVIRONMENT_TABLE
from nbi.plot_locations import assert_no_coordinates, load_plot_ids, load_plot_locations

# %% Set-up paths
output_path = ENVIRONMENT_TABLE

# Optional: python environment_to_forcing_table.py [output.csv]
# Ignore flags (e.g. Jupyter --f=kernel.json) so notebook mode keeps defaults.
_cli_args = [a for a in sys.argv[1:] if not a.startswith("-")]
if len(_cli_args) >= 1:
    output_path = _cli_args[0]


# %% (In Jupyter debug, don't run this cell)
def main():
    # %% Open data
    plot_ids = load_plot_ids()
    locations = load_plot_locations(plot_ids)

    # %% Build table
    out = build_environment_table(locations)

    # %% Check data
    check_environment_table(out, plot_ids)

    # %% Write output
    assert_no_coordinates(out)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    out.to_csv(output_path, index=False)
    print(f"Wrote {output_path} ({len(out):,} rows, {out.shape[1]} columns)")


# %%
if __name__ == "__main__":
    main()
