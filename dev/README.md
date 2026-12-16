# Developer notes: Netherlands pilot (NBI)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24829105.svg)](https://doi.org/10.5281/zenodo.24829105)

This folder holds the code that builds the input tables of the Netherlands pilot of the Future Forests Forecast Challenge, and the decisions behind them. Participants need only the [root README](../README.md) and the Zenodo archive ([doi:10.5281/zenodo.24829105](https://doi.org/10.5281/zenodo.24829105)).

- **Column definitions and units:** [`zenodo/README.md`](zenodo/README.md), the archive README for participants (keep it in sync with the code)
- **Methods and decisions:** this file
- **Why plots, rows and values are missing:** [`missing_data/README.md`](../missing_data/README.md)

Run every command from `dev/`: all paths are relative to it and defined in `common/paths.py`.

## Layout

The scripts you run sit at the top of `dev/`; the code they use is grouped by table in the folders below them.

| Scripts (run these) | Role |
|------|------|
| `download_environment.py`, `download_climate.py` | Download terrain, soil and climate for a box around the Netherlands |
| `nbi_to_forecast_table.py` | Inventory table: load, build, check, write |
| `missing_data_report.py` | Why plots, rows and values are missing from the inventory table → [`../missing_data/`](../missing_data/) |
| `environment_to_forcing_table.py`, `climate_to_forcing_table.py` | Environment and climate tables |
| `release_zenodo.py` | Pack the tables and publish them as a new version on Zenodo ([Release on Zenodo](#release-on-zenodo)) |

| Code (imported by the scripts) | Role |
|------|------|
| `common/paths.py` | Every file and directory path |
| `common/coordinate_systems.py` | CRS codes and transformations, INSPIRE 1 km cell codes |
| `nbi/inventory.py` | NBI constants (tree classes, fate codes), column lists, plot-id parsing, loaders |
| `nbi/plot_locations.py` | Plot ids, confidential coordinates → INSPIRE 1 km cell, `assert_no_coordinates` |
| `forecast/table.py` | Plot-size standardisation, state and dynamics aggregation, table assembly |
| `forecast/checks.py`, `forecast/figures.py` | Checks and distribution figures of the inventory table |
| `forecast/missing.py` | Plot status per survey, non-missing values per column, the numbers of `missing_data/README.md` |
| `environment/`, `climate/` | `sources.py`: dataset settings, column lists, readers; `table.py`: cell means, plot → climate cell, derived variables, monthly aggregation; `checks.py`: checks of the table |

| Other | Role |
|------|------|
| `data/` | NBI tables (third-party, see [Inputs](#inputs)) |
| `tests/` | pytest tests and sample data |
| `zenodo/` | README and licence packed with the tables for Zenodo; `description.html`, the description of the Zenodo record |
| `LLM_PROMPTS.md` | Prompts given to the LLM (see [Use of an LLM](#use-of-a-large-language-model)) |

## Build the tables

Requires [uv](https://docs.astral.sh/uv/) (it installs Python ≥ 3.12 and the locked dependencies).

```bash
cd dev
uv sync

# 1. Download the forcing inputs (once; logins in Inputs)
uv run python download_environment.py          # ASTER GDEM + SoilGrids → data/environment/ (about 200 MB)
uv run python download_climate.py              # AgERA5 + ERA5-Land → data/environment/climate/ (about 5 GB, half a day)

# 2. Build the tables (output/ is not in git)
uv run python nbi_to_forecast_table.py         # → output/nbi_forecast.csv (seconds)
uv run python missing_data_report.py           # → ../missing_data/ (seconds; prints the numbers of its README)
uv run python environment_to_forcing_table.py  # → output/nbi_environment.csv (about 1 min)
uv run python climate_to_forcing_table.py      # → output/nbi_climate.csv (about 2 min, about 4 GB of memory)
```

The environment and climate tables need the forecast table (for the plot ids) and the confidential plot coordinates.

**Reproducibility:** the forecast table depends only on `data/`. A new download changes the forcing tables: the climate table gets newer months, the last two ERA5-Land months on Zenodo (October and November 2026) were preliminary and may be revised, and SoilGrids is downloaded from `latest`, so a new SoilGrids release changes the soil columns.

## Tests

```bash
uv run pytest      # about 3 s
```

The tests use small inputs and a sample of 18 NBI plot ids (`tests/data/`). They need neither the coordinates nor the downloaded forcings. `tests/test_end_to_end.py` checks that the inventory table is byte-identical to its reference, for the sample and for the full table (renewing the references: `tests/data/README.md`).

## Check a submission

The checker sits at the root of the repository (`../check_submission.py`) so that participants can run it without `dev/`; it needs Python 3 only. Give it files or folders (every `*.csv.gz` in a folder is checked):

```bash
python ../check_submission.py ../example_submission/AB1.csv.gz
python ../check_submission.py ../example_submission/
python ../check_submission.py <folder> --forecast-table output/nbi_forecast.csv
```

Errors (exit status 1): wrong file name or model_id length, missing or empty description file, wrong columns, no rows, empty values, a year outside 2022–2026, an unknown variable, member < 1, a non-finite prediction, duplicate rows, members not running 1…N, and a plot × species × variable × member without every year 2022–2026. With `--forecast-table`, plot ids must have NBI7 rows and species codes must occur in `nbi_forecast.csv`. A warning is given when a value does not have all N members. With several files, a last line counts the submissions that passed; the exit status is 1 if any failed. Its variable names are written out in the script; `tests/test_check_submission.py` checks that they match `nbi/inventory.py`.

`example_submission/` holds two synthetic submissions (invented plot ids and values).

## Inputs

### NBI tables (`data/`, in git)

| File | Source table in the public NBI7 Access database (version July 2024) |
|------|------|
| `NBI6_boomgegevens.csv` | `data_NBI6_boomgegevens` (exported with `mdb-export`) |
| `NBI6_plotmetingen.csv` | `data_NBI6_plotmetingen` |
| `NBI7_boomgegevens.csv` | `data_NBI7_boomgegevens` (English column names) |
| `NBI7_plotmetingen.csv` | `data_NBI7_plotmetingen` (English column names; also `plot_number_old` of replacement plots) |
| `NBI6_NBI7_permanent.csv` | `data_permanent_NBI6_NBI7` (permanent plots NBI6 → NBI7) |

Source: Stichting Probos, public NBI databases. Before 2026-11-25, `NBI6_boomgegevens.csv` held the MFV (2001–2005) tree table instead of NBI6 (details in [`missing_data/README.md`](../missing_data/README.md)).

### Plot coordinates (confidential, not in git)

`data/NBI7_coordinates.xlsx` (obtain it from the NBI data holders): sheet `plotdata`, columns `plotnummer`, `x`, `y` in RD New (EPSG:28992)

### Terrain and soil (downloaded, `data/environment/`, not in git)

`download_environment.py` requests a fixed box (3.2–7.3° E, 50.7–53.6° N) and skips existing files. `--only aster|soilgrids` downloads one dataset.

| Folder | Dataset | Access |
|--------|---------|--------|
| `aster_gdem_v3/` | ASTER GDEM v3 1° tiles `ASTGTMV003_<tile>_dem.tif`, N50–N53 × E003–E007 (tiles over sea do not exist) | NASA Earthdata login, [LP DAAC ASTGTM v003](https://lpdaac.usgs.gov/products/astgtmv003/) |
| `soilgrids/<prop>/<prop>_<depth>_mean.tif` | SoilGrids 2.0 `clay`, `silt`, `sand`, `phh2o`, six depths, cut from the global VRT on its own 250 m grid | open, [files.isric.org/soilgrids/latest/data](https://files.isric.org/soilgrids/latest/data/) |
| `soilgrids/wrb/MostProbable.tif` + `.rat.json` | SoilGrids 2.0 WRB most probable class and its legend | same |

**Earthdata login:** `~/.netrc` (`machine urs.earthdata.nasa.gov login <user> password <password>`, `chmod 600`), or a token in `EARTHDATA_TOKEN`

### Climate (downloaded, `data/environment/climate/`, not in git)

`download_climate.py` requests the box 50.5–54.0° N, 3.0–7.5° E from the Copernicus Climate Data Store.

| Folder | Dataset | Request |
|--------|---------|---------|
| `agera5/` | AgERA5 v2.0 (`sis-agrometeorological-indicators`), daily | one zip per variable and year: `2m_temperature` (24-hour mean, maximum, minimum), `precipitation_flux`, `reference_evapotranspiration`, `solar_radiation_flux`, `vapour_pressure`, `cloud_cover`, `10m_wind_speed` (24-hour means) |
| `era5_land_monthly/` | ERA5-Land monthly means (`reanalysis-era5-land-monthly-means`) | `era5land_monthly_sp.nc` (`surface_pressure`, `monthly_averaged_reanalysis`), `era5land_monthly_strd.nc` (`surface_thermal_radiation_downwards`, `monthly_averaged_reanalysis_by_hour_of_day` at 00:00) |

**CDS login:** API url and key in `~/.cdsapirc` ([instructions](https://cds.climate.copernicus.eu/how-to-api))

## Decisions

### Confidentiality

- Plot coordinates never leave `data/NBI7_coordinates.xlsx`: it is gitignored (`*coordinates*`), and `assert_no_coordinates` refuses every table with a location column before it is written.
- Downloads request a fixed box around the Netherlands, never plot locations.
- Plots are located only by their INSPIRE 1 km cell (`inspire_1km_cell`, EEA code such as `1kmE3960N3200`: lower-left corner in km, ETRS89-LAEA, EPSG:3035). Every forcing is computed for that cell, never at the plot.
- No noise is added to the climate. A plot's series can be matched to its public 0.1° cell (about 11 × 7 km), which is coarser than the 1 km cell that is published anyway.

### Inventory table

- **Plots:** plot ids are NBI7 ids. Where NBI7 could not find an earlier point, it set up a replacement plot at the same location (id ≥ 91000, old id in `plot_number_old`); the NBI6 data of the old id take the replacement id (53 plots with NBI6 rows, 52 of them with NBI7 rows). Trees cannot be re-identified across the two ids, so these plots are not permanent. The table keeps only plots whose NBI7 state is known: every plot of the NBI7 plot table except stand forms 92 (no permission), 93 (inaccessible), 94 (not visited) and 96 (not in selection). It holds the 3,116 plots with NBI7 rows, the plots to forecast, and 65 plots with NBI6 rows only, which NBI7 found deforested, not forest or without living trees. The NBI6 rows of the 209 plots that NBI7 did not survey are dropped (`missing_data/README.md`, §2).
- One row per plot × survey × species with living trees; a species absent from a survey has no row, except on permanent plots: a species whose NBI6 trees were all harvested or died by NBI7 gets an NBI7 row with 0 stems, so that its harvest and mortality have a row (318 rows on 227 plots, 26 of them without any living tree). On these rows basal area and volume growth are 0, DBH and DBH growth NA, recruitment 0 (NA where the NBI7 forest area is 0). `year`, `permanent` and `plot_area_ha` are plot values, repeated on each species row; every other value is per species. `year` is the year of the survey date. `species_code` is the NBI code (`lookup_NBI7_Boomsoort`).
- **Living trees:** NBI6 tree class 1–3, NBI7 class 1–4 (class 4 is "dead" in NBI6 but "suppressed" in NBI7), DBH ≥ 5 cm
- **Plot-size standardisation:** NBI tree plots are circles of 5–20 m radius, chosen so that about 20 trees ≥ 5 cm fall inside; at stand edges only the forested part counts (`plot_area_ha`). Every plot is put on one reference patch of **0.1257 ha** (the 20 m circle). Each tallied tree becomes `round(stems_per_ha × 0.1257)` identical copies, where `stems_per_ha` = 10,000 / plot area in m² (NBI7 `stems_per_ha`, NBI6 `NstamHA`). Rounding uses the largest-remainder method within each plot × species, so Σ copies = round(Σ stems_per_ha × 0.1257) and plot totals stay unbiased at every radius: the table reproduces the official plot basal area with median ratio 1.000. Trees tallied outside the current circle (`stems_per_ha` = 0) get 0 copies. Stem numbers (`n_stems_ha`, `harvest_stems_ha`, `mortality_stems_ha`) and basal area are the sums over the copies ÷ 0.1257 ha (per ha). `dbh_mean_cm` is the mean over the patch stems.
- `volume_growth_m3_ha_yr` is Σ tree volume increment × `stems_per_ha` over the living trees of the species (NBI6 `Bijgroei_Volume_m3`, NBI7 `volume_increment_m3`: m³/yr per tree, given for living trees only). Over a plot this adds up to the official plot value (NBI6 `Bijgroei_volume_m3_ha_jaar`, NBI7 `volume_growth_m3_ha_yr`) on every plot, within 0.03 m³/ha/yr. It is NA where the official value is NA (3 NBI7 plots of stand form 95).
- **Dynamic variables** (DBH growth, recruitment, harvest, mortality) exist only on NBI7 rows of permanent plots (`data_permanent_NBI6_NBI7`). They are **NA, never 0**, on all NBI6 rows and on non-permanent plots, where trees cannot be re-identified.
- **DBH growth:** survivors only, DBH(NBI7) − DBH(NBI6)
- **Harvest** counts NBI6-living trees with NBI7 fate code 1 or 11. **Mortality** counts NBI6-living trees with fate code 2, 3, 8 or 9 (removed), or NBI7 tree class 5 (standing dead). NBI7 tree classes broken stem (6), lying stem (7) and lying pieces (8) are not counted. Both are per species and use the tree's NBI6 weight and NBI6 species code (the tree as it was when living; 18 of 4,883 such trees have another code in NBI7), so that per species NBI6 stems − harvest − mortality + recruits ≈ NBI7 stems.
- **Recruitment:** new trees ≥ 5 cm inside the smaller of the NBI6 and NBI7 circles, divided by that circle's area × the NBI7 forest share, so that a circle that grew does not turn existing trees into recruits. Ingrowth is not back-modelled.

### Environmental table

- One row per plot of the inventory table, located by its NBI7 coordinates: every plot id is an NBI7 id, and every plot has coordinates. A plot without coordinates would get NA forcings and no climate rows.
- **Terrain:** 33 × 33 points about 30 m apart cover the 1 km cell. Elevation is bilinear at each point; slope uses Horn's (1981) 3 × 3 stencil with neighbours 30 m away along true north and east. ASTER voids are skipped. Values are rounded to 1 m and 0.1°.
- **Soil:** 20 × 20 points 50 m apart; each takes the 250 m SoilGrids cell it falls in, so each SoilGrids cell counts in proportion to its overlap. Points without data (water, built-up area) are skipped; a value is NA only when no point in the cell has data. Texture and pH are the SoilGrids mean prediction (fine earth < 2 mm), rounded to 0.1 % and 0.1. The WRB (2006) group is the most frequent class; ties go to the lowest class number.
- **Aspect is not provided:** the aspect of a 1 km cell in the Netherlands carries almost no information.

### Climate table

- One row per plot × year × month from January 1979, for every plot with a known location (all plots, as in the environmental table)
- **Monthly values:** AgERA5 is daily: fluxes are summed (precipitation, shortwave radiation, evapotranspiration, climate moisture index), state variables are averaged (temperature, humidity, vapour pressure deficit, cloud cover, wind). Monthly maximum and minimum temperature are the means of the daily maxima and minima. ERA5-Land is used as monthly means: surface pressure as is, longwave radiation as the mean daily total × `n_days`. All values are rounded to 2 decimals.
- **Longwave radiation** comes from the by-hour-of-day product at 00:00 UTC, because the monthly averaged product is wrong for accumulated variables from September 2022 to February 2024 (known ERA5-Land issue).
- **Derived variables** follow FAO-56 (Allen et al. 1998, eq. 11–12), per day, then averaged: e_s = [e°(T_max) + e°(T_min)] / 2 with e°(T) = 0.6108 · exp(17.27 T / (T + 237.3)) kPa, and e_a is AgERA5's daily mean vapour pressure. Relative humidity = 100 · e_a / e_s, at most 100; vapour pressure deficit = e_s − e_a, at least 0; climate moisture index = precipitation − reference evapotranspiration.
- **Last month:** the last month with both AgERA5 days and an ERA5-Land monthly mean; each run prints the months left out and whether the last ERA5-Land month is preliminary (`expver` 0005). A month with fewer AgERA5 days than the calendar month has `complete_month = False`; its sums cover only `n_days` days and are not scaled up.
- **Cells:** AgERA5 and ERA5-Land share a 0.1° grid. Each plot is placed at the centre of its 1 km cell and takes the nearest climate cell with AgERA5 data on every day (3,181 plots in 431 cells). ERA5-Land has no data for 31 coastal and Wadden cells: their 88 plots take pressure and longwave radiation from the nearest ERA5-Land point with data (up to 29 km away); ties go to the southern, then the western point.
- **Days:** AgERA5 days are local-time days; ERA5-Land monthly means use UTC (the daily longwave total is the 00:00 → 24:00 UTC accumulation).

## Release on Zenodo

The archive holds the three tables, the species codes of the root folder, and the README and licence in `zenodo/`. `release_zenodo.py` packs it and publishes it as a new version of the record [doi:10.5281/zenodo.24829105](https://doi.org/10.5281/zenodo.24829105). This DOI always opens the latest version; each version also gets a DOI of its own. The header of the script says how to give it a Zenodo token.

```bash
uv run python release_zenodo.py                      # pack output/zenodo/dutch-forecast-challenge-pilot.zip, compare it with Zenodo
uv run python release_zenodo.py --upload             # new version, left as a draft: check it on Zenodo, then click Publish
uv run python release_zenodo.py --upload --publish   # new version, published (cannot be undone)
```

Each new version takes its description from `zenodo/description.html`; the other metadata (title, authors, licence) are copied from the latest version. Before a release, update the row counts and months in `zenodo/README.md` and `zenodo/description.html` to match the tables (a test checks that the two files agree).

## Licence

- **Code:** MIT ([`../LICENSE`](../LICENSE)), following the open-licence recommendation of the University of Freiburg's Open Science Policy
- **Output tables** (Zenodo): CC BY 4.0 ([`zenodo/LICENSE`](zenodo/LICENSE))
- **NBI tables in `data/`:** third-party data of Stichting Probos, not covered by either licence; their terms are in `data/NBI6_README.md` and `data/NBI7_README.md`.

## Use of a large language model

From 2026-11-25 on, changes to this repository are made with the help of an LLM. The prompts are recorded in [`LLM_PROMPTS.md`](LLM_PROMPTS.md). Every change is reviewed by the author before it is committed.
