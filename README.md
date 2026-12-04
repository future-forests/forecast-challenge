# Forecast challenge: Netherlands pilot (NBI)

We are designing a forest forecasting challenge based on National Forest Inventory (NFI) data. Modelling groups initialise process-based models (e.g. iLand, ForClim) with historical inventory data and predict the forest state at a later inventory. Because the predictions are made before that inventory is released, this is a true out-of-sample validation.

This repository is the **pilot for the Netherlands**. It turns the Dutch National Forest Inventory (Nederlandse Bosinventarisatie, NBI) into one challenge table, with two companion tables of forcings per plot: static terrain and soil (see [Environmental forcing](#environmental-forcing)) and monthly climate (see [Climate forcing](#climate-forcing)):

- **NBI6** (2012–2013) and **NBI7** (2017–2021) are the historical inventories that participants use to initialise their models.
- Participants will submit predictions for **NBI8**, expected by end of April 2027.

## Output

| File | Content |
|------|---------|
| `output/nbi_forecast.csv` | inventory table, one row per plot × survey × species |
| `output/nbi_environment.csv` | static terrain and soil forcings, one row per plot |
| `output/nbi_climate.csv` | monthly climate forcings, one row per plot × year × month |

The `output/` folder is **not stored in git** (the climate table alone is about 200 MB). The tables are published on Zenodo (link to follow) and can be rebuilt with the commands in [Setup and run](#setup-and-run).

**Spatial resolution: 1 km.** Plot locations are confidential. All forcings are therefore aggregated to the **INSPIRE 1 km × 1 km grid** (ETRS89-LAEA, EPSG:3035) and never computed at the exact plot centre. The INSPIRE Directive (2007/2/EC) defines this grid for pan-European data. EU-Forest (Mauri et al. 2017) aggregated NFI plots, including the Dutch ones, to the same grid for standardisation and privacy. Each plot's 1 km cell is published (`inspire_1km_cell`). Values at the exact plot location are not shared on Zenodo. See [Plot locations](#plot-locations-shared-at-1-km-only).

`output/nbi_forecast.csv` is a long table with one row per **plot × survey × species**. Each plot × species has at most two rows (NBI6, NBI7). A species absent from a survey has no row for that survey (no explicit zero rows). Plot-level values are repeated on each species row.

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

### Plot-size standardisation

NBI tree plots are circles of 5–20 m radius, chosen in the field so that about 20 trees ≥ 5 cm fall inside. At stand edges only the forested part counts. Raw counts per plot are therefore not comparable.

Every plot is put on one reference patch of **0.1257 ha** (the 20 m circle). Each tallied tree becomes `round(stems_per_ha × 0.1257)` identical copies, where `stems_per_ha` = 10,000 / plot area in m² (NBI7 `stems_per_ha`, NBI6 `NstamHA`). Rounding uses the largest-remainder method within each plot × species, so Σ copies = round(Σ stems_per_ha × 0.1257) and the plot totals stay unbiased at every radius: the table reproduces the official plot basal area with median ratio 1.000. Trees tallied outside the current circle (`stems_per_ha` = 0) get 0 copies. Harvest and mortality use the tree's NBI6 weight.

Recruitment uses only new trees inside the smaller of the NBI6 and NBI7 circles, divided by that circle's area × the NBI7 forest share. This way a circle that grew does not turn existing trees into recruits. Ingrowth is not back-modelled.

### Missing data

See [`missing_data/README.md`](missing_data/README.md) for why plots, rows and values are missing (not measured, not revisited, not forest, replacement plot ids, non-permanent plots). It includes figures of non-missing values per column.

Quality figures for each run are written to `output/checks/` (NBI6 vs NBI7 distributions).

## Environmental forcing

`output/nbi_environment.csv` holds the static environmental forcings: **one row per plot**, for every `plot_id` in the forecast table, and one column per forcing. Every forcing is a mean over the INSPIRE 1 km cell that holds the plot. Monthly climate is a separate table (see [Climate forcing](#climate-forcing)).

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
- **Soil:** 20 × 20 points 50 m apart. Each point takes the 250 m SoilGrids cell it falls in, so each SoilGrids cell counts in proportion to its overlap with the 1 km cell. Points without data (water, built-up area) are skipped. The WRB group is the most frequent class (ties go to the lowest class number). Soil is NA only when no point in the 1 km cell has data.

Plots in the same 1 km cell have identical values: 3,377 located plots lie in 3,242 cells. Aspect is not provided, because the aspect of a 1 km cell in the Netherlands carries almost no information. Values are rounded as listed above.

### Inputs

The inputs are not part of the repository. `download_environment.py` downloads them into `data/environment/` (gitignored). It requests a fixed box around the Netherlands (3.2–7.3° E, 50.7–53.6° N), never plot locations:

| Folder | Dataset | Access |
|--------|---------|--------|
| `data/environment/aster_gdem_v3/` | ASTER GDEM v3, the 1° tiles `ASTGTMV003_<tile>_dem.tif` of the box (N50–N53 × E003–E007; tiles over sea do not exist) | free NASA Earthdata login, [LP DAAC ASTGTM v003](https://lpdaac.usgs.gov/products/astgtmv003/) |
| `data/environment/soilgrids/<prop>/<prop>_<depth>_mean.tif` | SoilGrids 2.0 `clay`, `silt`, `sand`, `phh2o`, six depths, cut from the global VRT to the box on its own 250 m grid | open, [files.isric.org/soilgrids/latest/data](https://files.isric.org/soilgrids/latest/data/) |
| `data/environment/soilgrids/wrb/MostProbable.tif` + `MostProbable.rat.json` | SoilGrids 2.0 WRB most probable class and its legend | same |

**Earthdata login** (ASTER only). Put it in `~/.netrc` (`machine urs.earthdata.nasa.gov login <user> password <password>`, then `chmod 600 ~/.netrc`), or set a token from your Earthdata profile in the environment variable `EARTHDATA_TOKEN`. Credentials never go in the repository.

Citations: NASA/METI/AIST/Japan Spacesystems and U.S./Japan ASTER Science Team (2019), *ASTER Global Digital Elevation Model V003*, doi:10.5067/ASTER/ASTGTM.003. Poggio et al. (2021), *SoilGrids 2.0: producing soil information for the globe with quantified spatial uncertainty*, SOIL 7, 217–240, doi:10.5194/soil-7-217-2021 (CC BY 4.0). Directive 2007/2/EC of the European Parliament and of the Council establishing an Infrastructure for Spatial Information in the European Community (INSPIRE). Mauri, Strona & San-Miguel-Ayanz (2017), *EU-Forest, a high-resolution tree occurrence dataset for Europe*, Scientific Data 4, 160123, doi:10.1038/sdata.2016.123.

## Climate forcing

`output/nbi_climate.csv` holds the monthly climate: **one row per plot × year × month**, from January 1979 to the latest month available, for every plot of the forecast table with a known location (the same locations as `nbi_environment.csv`, see `location_plot_id`). Plots without a location have no rows.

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

**Cells.** AgERA5 and ERA5-Land share one grid of 0.1° cells (about 11 km north–south × 7 km east–west). Each plot is placed at the centre of its INSPIRE 1 km cell (see `inspire_1km_cell` in `nbi_environment.csv`), never at its exact location. It takes the nearest climate cell that has AgERA5 data on every day, which is the cell that centre lies in. Plots in the same cell have identical values: 3,377 plots lie in 442 cells. ERA5-Land has no data for 33 of these cells, on the coast and the Wadden Islands. Their 93 plots take pressure and longwave radiation from the nearest ERA5-Land point that has data, up to 29 km away. When two points are equally near, the southern one is used, then the western one.

**Days.** AgERA5 days are local-time days, as AgERA5 defines them. ERA5-Land monthly means use UTC: the daily longwave total is the 00:00 → 24:00 UTC accumulation.

**Derived variables** follow FAO-56 (Allen et al. 1998, eq. 11–12). They use AgERA5's daily mean vapour pressure e_a and the saturation vapour pressure e_s = [e°(T_max) + e°(T_min)] / 2, with e°(T) = 0.6108 · exp(17.27 T / (T + 237.3)) kPa. Relative humidity and vapour pressure deficit are computed per day, then averaged.

**Location.** The values are exact AgERA5 and ERA5-Land values, with no noise added. Anyone can therefore match a plot's series to its public 0.1° cell (about 11 × 7 km). This is coarser than the 1 km cell that is published anyway.

### Climate inputs

`download_climate.py` downloads the inputs from the Copernicus Climate Data Store into `data/environment/climate/` (gitignored, about 5 GB). It requests the box 50.5–54.0° N, 3.0–7.5° E, never plot locations:

| Folder | Dataset | Request |
|--------|---------|---------|
| `data/environment/climate/agera5/` | AgERA5 v2.0 (`sis-agrometeorological-indicators`), daily | one zip per variable and year: `2m_temperature` (24-hour mean, maximum, minimum), `precipitation_flux`, `reference_evapotranspiration`, `solar_radiation_flux`, `vapour_pressure` (24-hour mean), `cloud_cover` (24-hour mean), `10m_wind_speed` (24-hour mean) |
| `data/environment/climate/era5_land_monthly/` | ERA5-Land monthly means (`reanalysis-era5-land-monthly-means`) | one NetCDF per variable for the whole period: `era5land_monthly_sp.nc` (`surface_pressure`, `monthly_averaged_reanalysis`) and `era5land_monthly_strd.nc` (`surface_thermal_radiation_downwards`, `monthly_averaged_reanalysis_by_hour_of_day` at 00:00); downloaded again on every run, so they hold the latest published month |

**CDS login.** Create a free CDS account and put the API url and key in `~/.cdsapirc` ([instructions](https://cds.climate.copernicus.eu/how-to-api)). Accept the licence of both datasets once on their CDS pages. Credentials never go in the repository. The CDS runs about five requests per user at a time, so the full download (about 430 requests) takes roughly half a day. An interrupted run continues where it stopped, and a later run downloads only the files that lack recent days.

Citations: Boogaard et al. (2020), *Agrometeorological indicators from 1979 to present derived from reanalysis*, Copernicus Climate Change Service (C3S) Climate Data Store, doi:10.24381/cds.6c68c9bb. Muñoz Sabater (2019), *ERA5-Land monthly averaged data from 1950 to present*, C3S Climate Data Store, doi:10.24381/cds.68d2bb30. Both CC BY 4.0. Allen et al. (1998), *Crop evapotranspiration*, FAO Irrigation and Drainage Paper 56.

## Plot locations: shared at 1 km only

Exact plot locations are confidential and must not reach participants. Plots are shared only at the resolution of the INSPIRE 1 km × 1 km grid (ETRS89-LAEA, EPSG:3035). The INSPIRE Directive (2007/2/EC) defines this grid, and EU-Forest (Mauri et al. 2017) used it to publish NFI plots, including Dutch ones, for privacy reasons.

- `environment_to_forcing_table.py` and `climate_to_forcing_table.py` read `data/NBI7_coordinates.xlsx` in memory. `load_plot_locations` immediately reduces each plot to its 1 km cell, and every later step uses only that cell: cell means for terrain and soil, and the cell centre for the climate cell. No forcing is computed at the exact plot centre, so no published value carries more spatial detail than the 1 km cell.
- The published tables hold the 1 km cell code (`inspire_1km_cell`) and no coordinate column. All three pipelines refuse to write a table with a coordinate column (`assert_no_coordinates`).
- Through `plot_id`, the forecast table can be joined to the cell code, so each plot's inventory data is located to 1 km. Values at the exact plot location (the earlier point-sampled forcings) are not published on Zenodo.
- The download scripts request fixed boxes around the Netherlands, so no plot location is sent to any data provider.

## Data

| File | Description |
|------|-------------|
| `data/NBI6_boomgegevens.csv` | NBI6 trees, exported from the Access table `data_NBI6_boomgegevens` |
| `data/NBI6_plotmetingen.csv` | NBI6 plots |
| `data/NBI7_boomgegevens.csv` | NBI7 trees (English headers) |
| `data/NBI7_plotmetingen.csv` | NBI7 plots (English headers) |
| `data/NBI6_NBI7_permanent.csv` | Permanent plots NBI6 → NBI7 (`data_permanent_NBI6_NBI7`) |
| `data/nbi7_access/` | Public NBI7 Access database (gitignored) |
| `data/NBI7_coordinates.xlsx` | Plot coordinates (gitignored, never commit) |
| `data/environment/` | Terrain and soil rasters, and daily and monthly climate, for the forcing tables (gitignored, see above) |

Source: Stichting Probos, public NBI databases. Any publication using these data must include an acknowledgement to the Dutch Ministry of LVVN and cite the main report (Schelhaas et al., 2022, *Zevende Nederlandse Bosinventarisatie*, WOt-rapport 142). See `data/NBI6_README.md` and `data/NBI7_README.md`.

## Setup and run

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python download_environment.py             # → data/environment/aster_gdem_v3/, soilgrids/ (Earthdata login for ASTER)
uv run python download_climate.py                 # → data/environment/climate/ (CDS login; about half a day)
uv run python nbi_to_forecast_table.py            # → output/nbi_forecast.csv
uv run python environment_to_forcing_table.py     # → output/nbi_environment.csv (needs the forecast table)
uv run python climate_to_forcing_table.py         # → output/nbi_climate.csv (needs the forecast table)
```

The scripts have `# %%` cell markers, so they can be run cell-by-cell in VS Code. Register the kernel once with `uv run python -m ipykernel install --user --name=forecast-challenge`. Uncomment the autoreload lines at the top, and skip the `main()` cell when debugging.

| File | Role |
|------|------|
| `nbi_to_forecast_table.py` | Main entry: load, build, check, write |
| `nbi_to_forecast_table_helpers.py` | Loaders, standardisation, state and dynamics aggregation, checks |
| `download_environment.py` | Download ASTER GDEM v3 tiles and SoilGrids 2.0 layers for the box |
| `environment_to_forcing_table.py` | Main entry for the environmental forcing table |
| `environment_to_forcing_table_helpers.py` | Plot locations → INSPIRE 1 km cells, cell means of elevation, slope and soil, checks |
| `download_climate.py` | Download daily AgERA5 v2.0 and monthly ERA5-Land for the box from the CDS |
| `climate_to_forcing_table.py` | Main entry for the monthly climate table |
| `climate_to_forcing_table_helpers.py` | Reading AgERA5 / ERA5-Land, plot → cell, derived variables, monthly aggregation, checks |

## Use of a large language model

From 2026-11-25 on, changes to this repository are made with the help of an LLM. All prompts are recorded in [`LLM_PROMPTS.md`](LLM_PROMPTS.md). Every change is reviewed by the author before it is committed.
