###############################################################################
######  Missing data of the forecast table: plot status per survey and   ######
######  non-missing values per column → ../missing_data/                ######
###############################################################################
#
# Run after nbi_to_forecast_table.py. Writes plot_status.csv,
# plot_status_per_survey.png and non_missing_per_column.png to
# ../missing_data/, and prints the numbers quoted in ../missing_data/README.md
# (update the README by hand when they change).
#
# No plot coordinates are read or written.
#

# %% Libraries and functions
# Uncomment next two lines for interactive debugging (notebook mode):
# %load_ext autoreload
# %autoreload 2
import sys

import pandas as pd

from forecast.missing import plot_status, summary_lines, write_missing_data
from nbi.inventory import (
    load_nbi6_plots,
    load_nbi6_trees,
    load_nbi7_plots,
    load_nbi7_trees,
    load_permanent_plots,
    load_replacement_plots,
    load_stand_forms,
    use_replacement_ids,
)
from common.paths import (
    FORECAST_TABLE,
    MISSING_DATA_DIR,
    NBI6_PLOTS,
    NBI6_TREES,
    NBI7_PLOTS,
    NBI7_TREES,
    PERMANENT_PLOTS,
)

# %% Set-up paths
table_path = FORECAST_TABLE
out_dir = MISSING_DATA_DIR

# Optional: python missing_data_report.py [nbi_forecast.csv] [output_dir]
# Ignore flags (e.g. Jupyter --f=kernel.json) so notebook mode keeps defaults.
_cli_args = [a for a in sys.argv[1:] if not a.startswith("-")]
if len(_cli_args) >= 1:
    table_path = _cli_args[0]
if len(_cli_args) >= 2:
    out_dir = _cli_args[1]


# %% (In Jupyter debug, don't run this cell)
def main():
    # %% Open data (NBI6 rows of replaced plots take the replacement id, as in the table)
    table = pd.read_csv(table_path, dtype={"plot_id": str, "species_code": str})
    replaced_by = load_replacement_plots(NBI7_PLOTS)
    trees = use_replacement_ids(pd.concat(
        [load_nbi6_trees(NBI6_TREES), load_nbi7_trees(NBI7_TREES)], ignore_index=True),
        replaced_by)
    plots = use_replacement_ids(pd.concat(
        [load_nbi6_plots(NBI6_PLOTS), load_nbi7_plots(NBI7_PLOTS)], ignore_index=True),
        replaced_by)
    stand_forms = use_replacement_ids(load_stand_forms(NBI6_PLOTS, NBI7_PLOTS), replaced_by)
    permanent = load_permanent_plots(PERMANENT_PLOTS)

    # %% Plot status, files and numbers
    status = plot_status(table, stand_forms, trees)
    write_missing_data(table, status, out_dir)
    print("\n".join(summary_lines(table, status, plots, trees, permanent)))
    print(f"\nWrote plot_status.csv and two figures to {out_dir}")


# %%
if __name__ == "__main__":
    main()
