# Test data

## `nbi_sample/`

The folder holds the rows of 18 NBI plot ids, copied from the tables in `data/` (same source and terms: `data/NBI6_README.md`, `data/NBI7_README.md`). Four files are byte-for-byte copies of the selected lines. `NBI7_plotmetingen.csv` has quoted fields with line breaks, so it was copied through pandas with every value kept as its original text.

The plots were chosen to cover the cases of the forecast table:

| Case | Plots |
|------|-------|
| harvest on a permanent plot | 10476, 12138, 24455 |
| mortality on a permanent plot | 10476, 12122 |
| species lost to harvest or mortality (NBI7 row with 0 stems) | 12122, 24455 |
| recruits | 7220, 10476 |
| negative DBH growth | 17987 |
| edge plot (forest share < 0.95), permanent | 23504, 24455 |
| in both surveys, not permanent | 7892, 8550 |
| NBI6 only, kept: surveyed in NBI7 as deforested (stand form 95) | 64157 |
| NBI6 only, dropped: not surveyed in NBI7 (92 no permission, 93 inaccessible, absent from NBI7) | 4952, 11137, 8223 |
| NBI7 replacement plot (id ≥ 91000) whose NBI6 rows (old id) take its id | 91100 (old id 85708) |
| NBI7 replacement plot whose old id has no NBI6 rows (NBI6 stand form 93) | 91101 (old id 38950) |
| NBI7 tree outside the circle (`stems_per_ha` = 0) | 10476 |
| NBI6 tree outside the circle (unit tests only: the plot is dropped) | 11137 |
| NBI6 tree class 4 (dead in NBI6) | 8550 |
| in the NBI7 plot table, but no row in the forecast table | 7900 |

## `forecast_sample_reference.csv`

This file is the forecast table of these plots (12 plot ids: dropped plots have no rows; 85708 appears as 91100). It is identical to the lines of these plots in the full table. `test_end_to_end.py` also checks the full table through its SHA-256.

## Renewing the references

Only when a change of the table is intended (explain it in the commit message):

```bash
uv run python -c "
import nbi_to_forecast_table as e
from pathlib import Path
d = Path('tests/data/nbi_sample')
e.NBI6_TREES, e.NBI7_TREES = d / 'NBI6_boomgegevens.csv', d / 'NBI7_boomgegevens.csv'
e.NBI6_PLOTS, e.NBI7_PLOTS = d / 'NBI6_plotmetingen.csv', d / 'NBI7_plotmetingen.csv'
e.PERMANENT_PLOTS = d / 'NBI6_NBI7_permanent.csv'
e.output_path, e.checks_dir = Path('tests/data/forecast_sample_reference.csv'), Path('/tmp/checks')
e.main()"
uv run python nbi_to_forecast_table.py && shasum -a 256 output/nbi_forecast.csv  # → FULL_TABLE_SHA256
```
