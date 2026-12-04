# Forecast challenge: Netherlands pilot (NBI)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24827624.svg)](https://doi.org/10.5281/zenodo.24827624)

This repository builds the input tables of the **Netherlands pilot** of a forest forecasting challenge based on National Forest Inventory (NFI) data. Modelling groups initialise process-based models (e.g. iLand, ForClim) with the Dutch National Forest Inventory (Nederlandse Bosinventarisatie: **NBI6**, 2012–2013, and **NBI7**, 2017–2021) and predict the forest state at **NBI8**, expected by end of April 2027.

**The tables are published on Zenodo: [doi:10.5281/zenodo.24827624](https://doi.org/10.5281/zenodo.24827624).** Challenge participants only need the Zenodo files. This README explains how to rebuild them from the original sources, and documents their columns and methods.

| File | Rows (Zenodo) | Content |
|------|--------------:|---------|
| `nbi_forecast.csv` | 21,030 | inventory table, one row per plot × survey × species (3,442 plots) |
| `nbi_environment.csv` | 3,442 | static terrain and soil forcings, one row per plot |
| `nbi_climate.csv` | 1,938,398 | monthly climate, one row per plot × month (3,377 plots, January 1979 – October 2026) |

The tables join on `plot_id`. Plot locations are confidential: plots are located only by their INSPIRE 1 km cell (see [Plot locations](#plot-locations)).

## Reproduce the tables

Requires [uv](https://docs.astral.sh/uv/) (it installs Python ≥ 3.12 and the locked dependencies).

```bash
uv sync

# 1. Download the forcing inputs (once; see Inputs for the logins)
uv run python download_environment.py          # ASTER GDEM + SoilGrids → data/environment/ (about 200 MB)
uv run python download_climate.py              # AgERA5 + ERA5-Land → data/environment/climate/ (about 5 GB, half a day)

# 2. Build the tables
uv run python nbi_to_forecast_table.py         # → output/nbi_forecast.csv (seconds)
uv run python environment_to_forcing_table.py  # → output/nbi_environment.csv (about 1 min)
uv run python climate_to_forcing_table.py      # → output/nbi_climate.csv (about 2 min, about 4 GB of memory)
```

The environment and climate tables need the forecast table (for the plot ids) and the confidential plot coordinates (see [Inputs](#inputs)). Each script runs checks (coverage, value ranges, no coordinate column) before writing, and prints a summary. The forecast script also writes NBI6 vs NBI7 distribution figures to `output/checks/`. Each table script takes an optional output path as first argument, e.g. `uv run python nbi_to_forecast_table.py /tmp/nbi_forecast.csv`, to compare a rebuild with the Zenodo files.

**What to expect.** With the inputs of December 2026, the three scripts reproduce the Zenodo tables byte for byte. The forecast table depends only on the files in `data/`. A later download changes the forcing tables in three ways:

- the climate table gets the newer months;
- the last ERA5-Land month on Zenodo (October 2026) was preliminary and may be revised;
- SoilGrids is downloaded from `latest`, so a new SoilGrids release changes the soil columns.

`output/` is not stored in git.

The scripts have `# %%` cell markers, so they can be run cell by cell in VS Code. Register the kernel once with `uv run python -m ipykernel install --user --name=forecast-challenge`. Uncomment the autoreload lines at the top, and skip the `main()` cell when debugging.

| File | Role |
|------|------|
| `nbi_to_forecast_table.py` | Inventory table: load, build, check, write |
| `nbi_to_forecast_table_helpers.py` | Loaders, plot-size standardisation, state and dynamics aggregation, checks |
| `download_environment.py` | Download ASTER GDEM v3 tiles and SoilGrids 2.0 layers for a box around the Netherlands |
| `environment_to_forcing_table.py` | Environmental forcing table |
| `environment_to_forcing_table_helpers.py` | Plot locations → INSPIRE 1 km cells, cell means of elevation, slope and soil, checks |
| `download_climate.py` | Download daily AgERA5 v2.0 and monthly ERA5-Land for the box from the Copernicus Climate Data Store |
| `climate_to_forcing_table.py` | Monthly climate table |
| `climate_to_forcing_table_helpers.py` | Reading AgERA5 / ERA5-Land, plot → climate cell, derived variables, monthly aggregation, checks |
| `zenodo/` | README and licence packed with the tables for Zenodo (see [Releasing on Zenodo](#releasing-on-zenodo)) |

## Inputs

### NBI tables (in the repository)

| File | Source table in the public NBI7 Access database (version July 2024) |
|------|------|
| `data/NBI6_boomgegevens.csv` | `data_NBI6_boomgegevens` (exported with `mdb-export`) |
| `data/NBI6_plotmetingen.csv` | `data_NBI6_plotmetingen` |
| `data/NBI7_boomgegevens.csv` | `data_NBI7_boomgegevens` (English column names) |
| `data/NBI7_plotmetingen.csv` | `data_NBI7_plotmetingen` (English column names) |
| `data/NBI6_NBI7_permanent.csv` | `data_permanent_NBI6_NBI7` (permanent plots NBI6 → NBI7) |

Source: Stichting Probos, public NBI databases. Any publication using these data must include an acknowledgement to the Dutch Ministry of Agriculture, Fisheries, Food Security and Nature (LVVN) and cite the main report (Schelhaas et al., 2022, *Zevende Nederlandse Bosinventarisatie*, WOt-rapport 142). See `data/NBI6_README.md` and `data/NBI7_README.md`. The Access database itself (`data/nbi7_access/`, gitignored) is only needed to export the tables again.

### Plot coordinates (confidential, not in the repository)

The environment and climate scripts read `data/NBI7_coordinates.xlsx`: sheet `plotdata`, columns `plotnummer`, `x`, `y` in RD New (EPSG:28992). The coordinates are not public and must be obtained from the NBI data holders. The file is gitignored (`*coordinates*`) and must never be committed.

### Terrain and soil (downloaded)

`download_environment.py` downloads into `data/environment/` (gitignored). It requests a fixed box around the Netherlands (3.2–7.3° E, 50.7–53.6° N), never plot locations. Existing files are skipped.

| Folder | Dataset | Access |
|--------|---------|--------|
| `aster_gdem_v3/` | ASTER GDEM v3, the 1° tiles `ASTGTMV003_<tile>_dem.tif` of the box (N50–N53 × E003–E007; tiles over sea do not exist) | free NASA Earthdata login, [LP DAAC ASTGTM v003](https://lpdaac.usgs.gov/products/astgtmv003/) |
| `soilgrids/<prop>/<prop>_<depth>_mean.tif` | SoilGrids 2.0 `clay`, `silt`, `sand`, `phh2o`, six depths, cut from the global VRT to the box on its own 250 m grid | open, [files.isric.org/soilgrids/latest/data](https://files.isric.org/soilgrids/latest/data/) |
| `soilgrids/wrb/MostProbable.tif` + `MostProbable.rat.json` | SoilGrids 2.0 WRB most probable class and its legend | same |

**Earthdata login** (ASTER only). Put it in `~/.netrc` (`machine urs.earthdata.nasa.gov login <user> password <password>`, then `chmod 600 ~/.netrc`), or set a token from your Earthdata profile in the environment variable `EARTHDATA_TOKEN`. Use `--only aster` or `--only soilgrids` to download one dataset.

### Climate (downloaded)

`download_climate.py` downloads from the Copernicus Climate Data Store (CDS) into `data/environment/climate/` (gitignored). It requests the box 50.5–54.0° N, 3.0–7.5° E, never plot locations.

| Folder | Dataset | Request |
|--------|---------|---------|
| `agera5/` | AgERA5 v2.0 (`sis-agrometeorological-indicators`), daily | one zip per variable and year: `2m_temperature` (24-hour mean, maximum, minimum), `precipitation_flux`, `reference_evapotranspiration`, `solar_radiation_flux`, `vapour_pressure` (24-hour mean), `cloud_cover` (24-hour mean), `10m_wind_speed` (24-hour mean) |
| `era5_land_monthly/` | ERA5-Land monthly means (`reanalysis-era5-land-monthly-means`) | one NetCDF per variable for the whole period: `era5land_monthly_sp.nc` (`surface_pressure`, `monthly_averaged_reanalysis`) and `era5land_monthly_strd.nc` (`surface_thermal_radiation_downwards`, `monthly_averaged_reanalysis_by_hour_of_day` at 00:00) |

**CDS login.** Create a free CDS account and put the API url and key in `~/.cdsapirc` ([instructions](https://cds.climate.copernicus.eu/how-to-api)). Accept the licence of both datasets once on their CDS pages. The CDS runs about five requests per user at a time, so the full download (about 430 requests) takes roughly half a day. `--start` and `--end` (`YYYY-MM`) and `--dir` limit a run, e.g. for a short test.

**Updating.** An interrupted run continues where it stopped. A later run downloads again only the AgERA5 files that do not yet hold the last day of their last month (AgERA5 lags about 8 days), and the two ERA5-Land files, so they hold the latest published month.

Credentials are read from the files above and never go in the repository.

## Releasing on Zenodo

The Zenodo archive holds the three tables, and the data README and licence in `zenodo/` (written for challenge participants). To build it:

```bash
rm -rf output/zenodo && mkdir -p output/zenodo/dutch-forecast-challenge-pilot
cp zenodo/README.md zenodo/LICENSE output/nbi_forecast.csv output/nbi_environment.csv output/nbi_climate.csv \
   output/zenodo/dutch-forecast-challenge-pilot/
(cd output/zenodo && zip -r -X dutch-forecast-challenge-pilot.zip dutch-forecast-challenge-pilot -x '*.DS_Store')
```

Use the command line rather than Finder's *Compress*, which adds macOS metadata files (`__MACOSX/`). To extend the climate table to newer months, run `download_climate.py` and `climate_to_forcing_table.py` again, update the row counts and the last month in `zenodo/README.md`, build the archive, and upload it as a *New version* of the Zenodo record.

## Inventory table

`nbi_forecast.csv` is a long table with one row per **plot × survey × species**. Each plot × species has at most two rows (NBI6, NBI7). A species absent from a survey has no row for that survey (no explicit zero rows). Plot-level values are repeated on each species row.

| Column | Unit | Surveys | Definition |
|--------|------|---------|------------|
| `plot_id` | | both | NBI plot number (same id in NBI6 and NBI7) |
| `survey` | | both | `NBI6` or `NBI7` |
| `year` | | both | year of the survey date |
| `permanent` | | both | plot remeasured at the same location with trees re-identified (`data/NBI6_NBI7_permanent.csv`) |
| `species_code` | | both | NBI species code (`lookup_NBI7_Boomsoort`) |
| `plot_area_ha` | ha | both | forested area of the plot circle |
| `n_stems_patch` | stems per 0.1257 ha | both | living stems on the reference patch (see below) |
| `dbh_min_cm`, `dbh_mean_cm`, `dbh_max_cm` | cm | both | DBH of living stems; mean over the patch stems |
| `basal_area_m2_ha` | m²/ha | both | basal area of living stems |
| `volume_growth_m3_ha_yr` | m³/ha/yr | both | official plot volume increment (NBI6 `Bijgroei_volume_m3_ha_jaar`, NBI7 `volume_growth_m3_ha_yr`) |
| `dbh_growth_min_cm`, `_mean_cm`, `_max_cm` | cm over the interval | NBI7 | survivors: DBH(NBI7) − DBH(NBI6) |
| `recruitment_stems_ha` | stems/ha over the interval | NBI7 | new trees ≥ 5 cm inside the smaller of the two circles |
| `harvest_stems_patch` | stems per 0.1257 ha | NBI7 | NBI6-living trees harvested by NBI7 (fate codes 1, 11) |
| `mortality_stems_patch` | stems per 0.1257 ha | NBI7 | NBI6-living trees dead by NBI7: removed (fate codes 2, 3, 8, 9) or standing dead (NBI7 tree class 5). Broken stem (6), lying stem (7) and lying pieces (8) are not counted |

**Living trees:** NBI6 tree class 1–3, NBI7 class 1–4 (class 4 is "dead" in NBI6 but "suppressed" in NBI7), DBH ≥ 5 cm.

**Dynamic variables** (the last four groups) are computed only on NBI7 rows of permanent plots. They are **NA, never 0, on all NBI6 rows** and on non-permanent plots, where trees cannot be re-identified.

**Plot-size standardisation.** NBI tree plots are circles of 5–20 m radius, chosen in the field so that about 20 trees ≥ 5 cm fall inside. At stand edges only the forested part counts. Raw counts per plot are therefore not comparable. Every plot is put on one reference patch of **0.1257 ha** (the 20 m circle). Each tallied tree becomes `round(stems_per_ha × 0.1257)` identical copies, where `stems_per_ha` = 10,000 / plot area in m² (NBI7 `stems_per_ha`, NBI6 `NstamHA`). Rounding uses the largest-remainder method within each plot × species, so Σ copies = round(Σ stems_per_ha × 0.1257) and the plot totals stay unbiased at every radius: the table reproduces the official plot basal area with median ratio 1.000. Trees tallied outside the current circle (`stems_per_ha` = 0) get 0 copies. Harvest and mortality use the tree's NBI6 weight.

**Recruitment** uses only new trees inside the smaller of the NBI6 and NBI7 circles, divided by that circle's area × the NBI7 forest share. This way a circle that grew does not turn existing trees into recruits. Ingrowth is not back-modelled.

**Missing data.** See [`missing_data/README.md`](missing_data/README.md) for why plots, rows and values are missing (not measured, not revisited, not forest, replacement plot ids, non-permanent plots).

## Environmental table

`nbi_environment.csv` holds the static forcings: **one row per plot**, for every `plot_id` of the inventory table. Every forcing is a mean over the INSPIRE 1 km cell that holds the plot.

| Column | Unit | Source | Definition |
|--------|------|--------|------------|
| `plot_id` | | | NBI plot number (all plots of `nbi_forecast.csv`) |
| `location_plot_id` | | | plot whose location was used: `plot_id` itself, or for an NBI6 plot id without NBI7 coordinates its NBI7 replacement plot (id ≥ 91000, `plot_number_old`), set up at the same location. NA when no location is known: all forcings are then NA |
| `inspire_1km_cell` | | INSPIRE grid | 1 km cell holding the plot, EEA reference grid code `1km E<x> N<y>` written without spaces, e.g. `1kmE3960N3200`: lower-left corner in km, ETRS89-LAEA (EPSG:3035) |
| `elevation_m` | m | ASTER GDEM v3 | mean elevation over the 1 km cell, 1 m |
| `slope_deg` | ° | ASTER GDEM v3 | mean over the 1 km cell of the Horn (1981) 3 × 3 slope (30 m spacing), 0.1° |
| `soil_wrb_group` | | SoilGrids 2.0 | most frequent most-probable WRB (2006) reference soil group in the 1 km cell |
| `clay_<d>_pct`, `silt_<d>_pct`, `sand_<d>_pct` | % | SoilGrids 2.0 | mean prediction, fine earth fraction (< 2 mm), mean over the 1 km cell, 0.1 % |
| `ph_h2o_<d>` | pH | SoilGrids 2.0 | mean prediction, pH in water, mean over the 1 km cell, 0.1 |

`<d>` is one of the six SoilGrids depths: `0_5cm`, `5_15cm`, `15_30cm`, `30_60cm`, `60_100cm`, `100_200cm`.

**Cell means.** Each 1 km cell is covered by a regular grid of points, and the forcing is the mean over the points:

- **Terrain:** 33 × 33 points about 30 m apart, close to the ASTER resolution. Elevation is bilinear at each point. Slope uses Horn's 3 × 3 stencil at each point, with neighbours 30 m away along true north and east. ASTER voids are skipped.
- **Soil:** 20 × 20 points 50 m apart. Each point takes the 250 m SoilGrids cell it falls in, so each SoilGrids cell counts in proportion to its overlap with the 1 km cell. Points without data (water, built-up area) are skipped. The WRB group is the most frequent class (ties go to the lowest class number). A soil value is NA only when no point in the 1 km cell has data for that layer.

Plots in the same 1 km cell have identical values: 3,377 located plots lie in 3,242 cells. Aspect is not provided, because the aspect of a 1 km cell in the Netherlands carries almost no information. Values are rounded as listed above.

## Climate table

`nbi_climate.csv` holds the monthly climate: **one row per plot × year × month**, from January 1979 to the latest month available, for every plot of the inventory table with a known location (the same locations as `nbi_environment.csv`, see `location_plot_id`). Plots without a location have no rows.

| Column | Unit | Source | Definition |
|--------|------|--------|------------|
| `plot_id` | | | NBI plot number |
| `year`, `month` | | | calendar month |
| `n_days` | days | | days of the month with AgERA5 data |
| `complete_month` | | | `True` when `n_days` equals the number of days in the month |
| `temp_mean_c` | °C | AgERA5 | mean of the daily mean air temperature at 2 m |
| `temp_max_mean_c` | °C | AgERA5 | mean of the daily maximum air temperature at 2 m |
| `temp_min_mean_c` | °C | AgERA5 | mean of the daily minimum air temperature at 2 m |
| `precip_sum_mm` | mm | AgERA5 | monthly total precipitation |
| `rel_humidity_mean_pct` | % | AgERA5, derived | mean daily relative humidity, 100 · e_a / e_s, at most 100 |
| `vpd_mean_kpa` | kPa | AgERA5, derived | mean daily vapour pressure deficit, e_s − e_a, at least 0 |
| `cloud_cover_mean_pct` | % | AgERA5 | mean daily total cloud cover |
| `solar_radiation_sum_mj_m2` | MJ/m² | AgERA5 | monthly total downward shortwave radiation at the surface |
| `longwave_radiation_sum_mj_m2` | MJ/m² | ERA5-Land | monthly total downward longwave radiation at the surface |
| `wind_speed_mean_m_s` | m/s | AgERA5 | mean daily wind speed at 10 m |
| `pet_sum_mm` | mm | AgERA5 | monthly total FAO-56 Penman-Monteith reference evapotranspiration |
| `cmi_sum_mm` | mm | AgERA5, derived | climate moisture index, `precip_sum_mm` − `pet_sum_mm` |
| `surface_pressure_mean_kpa` | kPa | ERA5-Land | monthly mean surface air pressure |

**Monthly values.** Fluxes are summed over the days of the month (precipitation, radiation, evapotranspiration, climate moisture index). State variables are averaged (temperature, humidity, vapour pressure deficit, cloud cover, wind, pressure). Monthly maximum and minimum temperature are the means of the daily maxima and minima. AgERA5 monthly values are computed from unrounded daily values. Pressure and longwave radiation come from the ERA5-Land monthly means. Longwave radiation is the monthly mean of the daily total, multiplied by `n_days`. It is taken from the by-hour-of-day product at 00:00 UTC, not from the monthly averaged product. The monthly averaged product is wrong for accumulated variables from September 2022 to February 2024, and ECMWF will not correct it ([known issue](https://forum.ecmwf.int/t/issue-affecting-era5-land-monthly-averaged-reanalysis-for-the-period-september-2022-to-february-2024/2370)). Outside those months, the two products are identical. All values are rounded to 2 decimals.

**Last month.** The table ends at the last month that has both AgERA5 days and an ERA5-Land monthly mean. ERA5-Land publishes a month only after it has ended, so the latest AgERA5 month is often left out; each run prints which months are left out. The latest ERA5-Land month can be preliminary (`expver` 0005); each run prints it. A month with fewer AgERA5 days than the calendar month has `complete_month = False`. Its sums cover only `n_days` days and are not scaled up.

**Cells.** AgERA5 and ERA5-Land share one grid of 0.1° cells (about 11 km north–south × 7 km east–west). Each plot is placed at the centre of its INSPIRE 1 km cell, never at its exact location. It takes the nearest climate cell that has AgERA5 data on every day, which is the cell that centre lies in. Plots in the same cell have identical values: 3,377 plots lie in 442 cells. ERA5-Land has no data for 33 of these cells, on the coast and the Wadden Islands. Their 93 plots take pressure and longwave radiation from the nearest ERA5-Land point that has data, up to 29 km away. When two points are equally near, the southern one is used, then the western one.

**Days.** AgERA5 days are local-time days, as AgERA5 defines them. ERA5-Land monthly means use UTC: the daily longwave total is the 00:00 → 24:00 UTC accumulation.

**Derived variables** follow FAO-56 (Allen et al. 1998, eq. 11–12). They use AgERA5's daily mean vapour pressure e_a and the saturation vapour pressure e_s = [e°(T_max) + e°(T_min)] / 2, with e°(T) = 0.6108 · exp(17.27 T / (T + 237.3)) kPa. Relative humidity and vapour pressure deficit are computed per day, then averaged.

**No noise.** The values are exact AgERA5 and ERA5-Land values. Anyone can therefore match a plot's series to its public 0.1° cell (about 11 × 7 km). This is coarser than the 1 km cell that is published anyway.

## Plot locations

Exact plot locations are confidential and must not reach participants. Plots are shared only at the resolution of the INSPIRE 1 km × 1 km grid (ETRS89-LAEA, EPSG:3035). The INSPIRE Directive (2007/2/EC) defines this grid, and EU-Forest (Mauri et al. 2017) used it to publish NFI plots, including Dutch ones, for privacy reasons. The code keeps to four rules, which any change must preserve:

- `load_plot_locations` (in `environment_to_forcing_table_helpers.py`) reads the coordinates in memory and immediately reduces each plot to its 1 km cell. Every later step uses only that cell: cell means for terrain and soil, and the cell centre for the climate cell. No forcing is computed at the exact plot centre.
- The tables hold the 1 km cell code (`inspire_1km_cell`) and no coordinate column. All three scripts refuse to write a table with a coordinate column (`assert_no_coordinates`).
- The download scripts request fixed boxes around the Netherlands, so no plot location is sent to any data provider.
- Coordinates and anything derived from them at plot level stay out of git (`.gitignore`: `data/NBI7_coordinates.xlsx`, `*coordinates*.csv`, `*coordinates*.xlsx`, `private/`).

## Citation and sources

Please cite the Zenodo record, [doi:10.5281/zenodo.24827624](https://doi.org/10.5281/zenodo.24827624) (the record page gives the full citation). Cite the sources as well:

- **NBI:** Schelhaas et al. (2022), *Zevende Nederlandse Bosinventarisatie*, WOt-rapport 142, with an acknowledgement to the Dutch Ministry of LVVN (see [NBI tables](#nbi-tables-in-the-repository)).
- **AgERA5:** Boogaard et al. (2020), *Agrometeorological indicators from 1979 to present derived from reanalysis*, Copernicus Climate Change Service (C3S) Climate Data Store, doi:10.24381/cds.6c68c9bb (CC BY 4.0).
- **ERA5-Land:** Muñoz Sabater (2019), *ERA5-Land monthly averaged data from 1950 to present*, C3S Climate Data Store, doi:10.24381/cds.68d2bb30 (CC BY 4.0). Contains modified Copernicus Climate Change Service information (2026).
- **ASTER GDEM:** NASA/METI/AIST/Japan Spacesystems and U.S./Japan ASTER Science Team (2019), *ASTER Global Digital Elevation Model V003*, doi:10.5067/ASTER/ASTGTM.003.
- **SoilGrids:** Poggio et al. (2021), *SoilGrids 2.0: producing soil information for the globe with quantified spatial uncertainty*, SOIL 7, 217–240, doi:10.5194/soil-7-217-2021 (CC BY 4.0).
- **INSPIRE grid:** Directive 2007/2/EC of the European Parliament and of the Council establishing an Infrastructure for Spatial Information in the European Community (INSPIRE). Mauri, Strona & San-Miguel-Ayanz (2017), *EU-Forest, a high-resolution tree occurrence dataset for Europe*, Scientific Data 4, 160123, doi:10.1038/sdata.2016.123.
- **FAO-56:** Allen et al. (1998), *Crop evapotranspiration*, FAO Irrigation and Drainage Paper 56.

## Licence

- **Code:** MIT ([`LICENSE`](LICENSE)), following the open-licence recommendation of the University of Freiburg's Open Science Policy.
- **Output tables** (Zenodo): CC BY 4.0 ([`zenodo/LICENSE`](zenodo/LICENSE)).
- **NBI tables in `data/`:** third-party data of Stichting Probos, not covered by either licence; their terms are in `data/NBI6_README.md` and `data/NBI7_README.md`.

## Use of a large language model

From 2026-11-25 on, changes to this repository are made with the help of an LLM. All prompts are recorded in [`LLM_PROMPTS.md`](LLM_PROMPTS.md). Every change is reviewed by the author before it is committed.
