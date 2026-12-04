###############################################################################
######  Convert daily AgERA5 v2.0 and monthly ERA5-Land climate to a     ######
######  monthly climate forcing table (one row per plot × year × month)  ######
###############################################################################
#
# Inputs (download_climate.py, gitignored; see README):
#   data/environment/climate/agera5/<name>_<year>_<months>.zip      daily, one NetCDF per day
#   data/environment/climate/era5_land_monthly/era5land_monthly_<sp|strd>.nc  monthly means
#
# Variables (monthly; mean = mean of the daily values, sum = monthly total)
# ---------
#   plot_id                       NBI plot number, located plots of output/nbi_forecast.csv
#   year, month                   calendar month
#   n_days                        days of the month with AgERA5 data
#   complete_month                n_days = number of days in the month
#   temp_mean_c                   mean of daily mean air temperature at 2 m, °C
#   temp_max_mean_c               mean of daily maximum air temperature, °C
#   temp_min_mean_c               mean of daily minimum air temperature, °C
#   precip_sum_mm                 precipitation, mm
#   rel_humidity_mean_pct         relative humidity (FAO-56, from vapour pressure), %
#   vpd_mean_kpa                  vapour pressure deficit (FAO-56), kPa
#   cloud_cover_mean_pct          total cloud cover, %
#   solar_radiation_sum_mj_m2     downward shortwave radiation, MJ m-2
#   longwave_radiation_sum_mj_m2  downward longwave radiation (ERA5-Land), MJ m-2
#   wind_speed_mean_m_s           wind speed at 10 m, m s-1
#   pet_sum_mm                    FAO-56 reference evapotranspiration, mm
#   cmi_sum_mm                    climate moisture index: precipitation − pet, mm
#   surface_pressure_mean_kpa     surface air pressure (ERA5-Land), kPa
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

from climate_to_forcing_table_helpers import (
    CLIMATE_DIR,
    build_climate_table,
    build_daily_cells,
    check_climate_table,
)
from environment_to_forcing_table_helpers import load_plot_ids, load_plot_locations
from nbi_to_forecast_table_helpers import assert_no_coordinates

DEFAULT_OUTPUT = "output/nbi_climate.csv"


# %% Set-up paths
output_path = DEFAULT_OUTPUT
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
