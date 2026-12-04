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
# Variables
# ---------
#   plot_id                  NBI plot number, all plots of output/nbi_forecast.csv
#   location_plot_id         plot whose location was used: plot_id itself, or the
#                            NBI7 replacement plot (≥ 91000) of an NBI6 plot id;
#                            NA (and all forcings NA) when no location is known
#   inspire_1km_cell         INSPIRE 1 km cell holding the plot (EEA code,
#                            ETRS89-LAEA, e.g. 1kmE3960N3200)
#   elevation_m              ASTER GDEM v3, mean over the 1 km cell, 1 m
#   slope_deg                mean over the 1 km cell of the Horn 3 × 3 slope
#                            (30 m spacing), 0.1°
#   soil_wrb_group           SoilGrids most frequent WRB (2006) reference soil
#                            group in the 1 km cell
#   clay/silt/sand_<d>_pct   SoilGrids mean, fine earth fraction, %, 6 depths,
#                            mean over the 1 km cell
#   ph_h2o_<d>               SoilGrids mean pH in water, 6 depths, mean over the cell
#   <d> = 0_5cm 5_15cm 15_30cm 30_60cm 60_100cm 100_200cm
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

from environment_to_forcing_table_helpers import (
    build_environment_table,
    check_environment_table,
    load_plot_ids,
    load_plot_locations,
)
from nbi_to_forecast_table_helpers import assert_no_coordinates

DEFAULT_OUTPUT = "output/nbi_environment.csv"


# %% Set-up paths
output_path = DEFAULT_OUTPUT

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
